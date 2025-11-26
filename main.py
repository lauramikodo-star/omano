import logging
import aiohttp
import json
import os
from telegram import Update, ReplyKeyboardRemove, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
)
from enum import Enum

# Define conversation states using Enum for better readability
class ConversationStates(Enum):
    MAIN_MENU = 0
    LOGIN_ND = 1
    LOGIN_PASSWORD = 2
    ND_FACT_INPUT = 3
    VOUCHER_ND_INPUT = 4
    VOUCHER_CODE_INPUT = 5
    GET_NCLI_INPUT = 6
    REGISTER_ND_INPUT = 7
    REGISTER_NCLI_INPUT = 8
    REGISTER_MOBILE_INPUT = 9
    REGISTER_EMAIL_INPUT = 10
    REGISTER_PASSWORD1_INPUT = 11
    REGISTER_PASSWORD2_INPUT = 12
    REGISTER_OTP_INPUT = 13
    VOUCHER_LTE_ND_INPUT = 14
    VOUCHER_LTE_CODE_INPUT = 15
    GET_NCLI_4GLTE_INPUT = 16  # State for 4G LTE NCLI

# Configuration
# UPDATED: Fixed domain and removed trailing spaces
API_URL = "https://myidoom.at.dz/api"
PAIEMENT_URL = "https://paiement.algerietelecom.dz/AndroidApp"

# Static Basic Auth for login endpoint (decoded: usr-myidoom:Neid!1794)
LOGIN_BASIC_AUTH = "Basic dXNyLW15aWRvb206TmVpZEshMTc5NA=="

# 🔒 Embed your Telegram Bot Token directly here
TOKEN = "8579261525:AAFFPW9GhpsOjDF1pYWSyar8DnhV-P_1wkU"  # ❗ Replace with your actual Telegram Bot Token - **SECURITY WARNING BELOW**

# ------------------------ SECURITY WARNING ------------------------
# Embedding your bot token directly in the code is **NOT RECOMMENDED**
# for production environments. If this code is shared publicly (e.g., on
# platforms like GitHub), your bot token will be exposed, potentially
# allowing unauthorized access and control of your bot.
#
# It's strongly advised to use environment variables or a more secure
# method to manage your bot token, especially for publicly accessible code.
# For example, using os.environ.get('TELEGRAM_BOT_TOKEN')
# -------------------------------------------------------------------

# Logging configuration
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- Formatting Functions ---
async def format_account_info(data: dict) -> str:
    """Formats account information for display."""
    # UPDATED: Handle new flat API response structure
    info = data  # Direct access for new flat structure
    
    return (
        "📊 *معلومات الحساب:*\n\n"
        f"👤 *الاسم*: {info.get('prenom', 'غير متوفر')} {info.get('nom', '')}\n"
        f"📱 *رقم الهاتف (ND)*: `{info.get('nd', 'غير متوفر')}`\n"
        f"🏠 *العنوان*: {info.get('adresse', 'غير متوفر')}\n"
        f"📡 *العرض*: {info.get('offre', 'غير متوفر')}\n"
        f"⚡ *السرعة*: {info.get('speed', 'غير متوفرة')} Mbps\n"
        f"💲 *الرصيد*: `{info.get('credit', '0')} DA`\n"
        f"💰 *الأيام المتبقية*: `{info.get('balance', '0')} يوم`\n"
        f"📅 *تاريخ الانتهاء*: {info.get('dateexp', 'غير متوفر')}\n"
        f"📞 *الهاتف المحمول*: `{info.get('mobile', 'غير متوفر')}`\n"
        f"📧 *البريد الإلكتروني*: {info.get('email', 'غير متوفر')}\n"
        f"🆔 *رقم الزبون (NCLI)*: `{info.get('ncli', 'غير متوفر')}`\n"
        f"📊 *الحالة*: {info.get('status', 'غير متوفر')}\n"
        f"💫 *النوع*: {info.get('type1', 'غير متوفر')}"
    )

async def format_nd_fact_info(data: dict) -> str:
    """Formats bill check information for display."""
    info_data = data.get('INFO', {})
    if not info_data:
        return f"❌ فشل في الحصول على معلومات الرقم.\nالرسالة: {data.get('message', 'خطأ غير معروف')}"

    return (
        "*📊 معلومات الرقم*\n\n"
        f"📱 *الرقم*: `{info_data.get('nd', 'غير متوفر')}`\n"
        f"💰 *الرصيد*: `{info_data.get('credit', '0')} DA`"
    )

async def format_voucher_response(response: dict) -> str:
    """Formats voucher recharge response for display."""
    code = response.get('code', '')
    trans_info = response.get('TRANS')
    message = response.get('message', 'خطأ غير معروف')

    if str(code) == "0":
        if isinstance(trans_info, dict):
            transaction_num = trans_info.get('num_trans', 'غير متوفر')
            date_transaction = trans_info.get('date_transaction', 'غير متوفر')
            heure_transaction = trans_info.get('heure_transaction', 'غير متوفر')
            service = trans_info.get('service', 'غير متوفر')
            return (
                "✅ *تم شحن الرصيد بنجاح!*\n"
                "*📊 معلومات العملية:*\n\n"
                f"🔢 *رقم العملية*: `{transaction_num}`\n"
                f"📅 *التاريخ*: `{date_transaction}`\n"
                f"⏱️ *الوقت*: `{heure_transaction}`\n"
                f"⚙️ *الخدمة*: `{service}`"
            )
        else:
            return "✅ *تم شحن الرصيد بنجاح، ولكن بدون تفاصيل العملية.*"
    else:
        error_map = {
            "9": "رمز القسيمة غير صالح أو مستخدم.",
        }
        specific_message = error_map.get(str(code), message)
        return f"❌ *فشل في شحن الرصيد.*\n*رمز الخطأ*: `{code}`\n*الرسالة*: {specific_message}"

async def format_ncli_response(ncli: str) -> str:
    """Formats NCLI retrieval response for display."""
    return (
        "*✅ تم العثور على رقم الزبون*\n\n"
        f"🆔 *رقم الزبون (NCLI)*: `{ncli}`\n\n"
        "📝 _احفظ هذا الرقم لاستخدامه في عمليات التسجيل والشحن._"
    )

async def format_register_response(response: dict) -> str:
    """Formats initial registration response."""
    code = str(response.get("code", "-1"))
    message = response.get("message", "❌ فشل في التسجيل.")

    if code == "5":
        return "✅ تم إنشاء الحساب بنجاح!\n🔑 يرجى إدخال رمز التحقق (OTP) الذي تلقيته عبر SMS لتأكيد التسجيل."
    elif code == "1":
        return f"ℹ️ معلومة: {message}"
    elif code == "0":
        return f"✅ نجاح: {message} (قد يتطلب تفعيل إضافي)"
    else:
        error_map = {
            "2": "رقم الهاتف أو NCLI مستخدم بالفعل.",
            "3": "كلمة المرور غير متطابقة أو غير صالحة.",
            "4": "بيانات غير صالحة (مثل البريد الإلكتروني).",
        }
        specific_message = error_map.get(code, message)
        return f"❌ *فشل التسجيل.*\n*رمز الخطأ*: `{code}`\n*الرسالة*: {specific_message}"

async def format_confirm_register_response(response: dict) -> str:
    """Formats registration confirmation (OTP) response."""
    token = response.get("meta_data", {}).get("original", {}).get("token") or \
            response.get("data", {}).get("original", {}).get("token")

    if token:
        return "✅ *تم تأكيد التسجيل بنجاح!* يمكنك الآن تسجيل الدخول باستخدام بياناتك."
    else:
        message = response.get("message", "فشل تأكيد التسجيل. رمز OTP غير صحيح أو منتهي الصلاحية.")
        code = response.get("code", "")
        return f"❌ *فشل تأكيد التسجيل.*\n*رمز الخطأ*: `{code}`\n*الرسالة*: {message}"

# --- Helper: Build Main Menu Keyboard ---
def get_main_menu_keyboard(is_logged_in: bool = False) -> InlineKeyboardMarkup:
    """Builds the main menu keyboard based on login status."""
    if is_logged_in:
        keyboard = [
            [
                InlineKeyboardButton("📊 معلومات الحساب", callback_data="account_info"),
                InlineKeyboardButton("🧾 تحقق من الفواتير (ADSL/Fibre)", callback_data="nd_fact"),
            ],
            [
                InlineKeyboardButton("💳 شحن (ADSL/Fibre) بالقسيمة", callback_data="recharge_voucher"),
                InlineKeyboardButton("📶 شحن (4G LTE) بالقسيمة", callback_data="recharge_voucher_lte"),
            ],
            [
                InlineKeyboardButton("🆔 NCLI (ADSL/Fibre)", callback_data="get_ncli"),
                InlineKeyboardButton("🆔 NCLI (4G LTE)", callback_data="get_ncli_4glte"),
            ],
            [
                InlineKeyboardButton("🚪 تسجيل الخروج", callback_data="logout"),
                InlineKeyboardButton("❓ مساعدة", callback_data="help_menu"),
            ],
        ]
    else:
        keyboard = [
            [
                InlineKeyboardButton("🔑 تسجيل الدخول", callback_data="login"),
                InlineKeyboardButton("📝 تسجيل حساب جديد", callback_data="register"),
            ],
            [
                InlineKeyboardButton("🧾 تحقق من الفواتير (ADSL/Fibre)", callback_data="nd_fact"),
                InlineKeyboardButton("🆔 NCLI (ADSL/Fibre)", callback_data="get_ncli"),
            ],
            [
                InlineKeyboardButton("🆔 NCLI (4G LTE)", callback_data="get_ncli_4glte"),
                InlineKeyboardButton("📶 شحن (4G LTE) بالقسيمة", callback_data="recharge_voucher_lte"),
            ],
            [
                InlineKeyboardButton("❓ مساعدة", callback_data="help_menu")
            ]
        ]
    return InlineKeyboardMarkup(keyboard)

# --- API Client Class ---
class APIClient:
    def __init__(self, base_url, paiement_url):
        self.base_url = base_url
        self.paiement_url = paiement_url
        self.session = None
        self._default_mobile_headers = {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "Dart/3.0 (dart:io)",
            "Accept-Encoding": "gzip",
            "Accept": "application/json",
        }
        self._default_paiement_headers = {
            "Authorization": "Basic VEdkNzJyOTozUjcjd2FiRHNfSGpDNzg3IQ==",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 10; M2004J19C MIUI/V12.0.4.0.QJCMIXM)",
            "Host": "paiement.algerietelecom.dz",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
        }
        # UPDATED: Add static Basic auth for login endpoint
        self._login_basic_auth = LOGIN_BASIC_AUTH

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def _request(self, method: str, url: str, **kwargs) -> tuple[int, dict | str]:
        """Internal helper for making requests and handling common errors."""
        try:
            async with self.session.request(method, url, **kwargs) as response:
                status_code = response.status
                try:
                    json_response = await response.json(content_type=None)
                    logger.debug(f"API Response JSON ({status_code}) for {url}: {json_response}")
                    return status_code, json_response
                except (json.JSONDecodeError, aiohttp.ContentTypeError):
                    text_response = await response.text()
                    logger.debug(f"API Response Text ({status_code}) for {url}: {text_response[:500]}...")
                    if status_code != 200:
                        return status_code, {"error": "Server returned non-JSON response", "details": text_response.strip()}
                    return status_code, text_response.strip()

        except aiohttp.ClientConnectorError as e:
            logger.error(f"❌ Network connection error for {url}: {e}")
            return 503, {"error": "Network connection failed", "details": str(e)}
        except aiohttp.ClientError as e:
            logger.error(f"❌ Client error during API request to {url}: {e}")
            return 500, {"error": "API client error", "details": str(e)}
        except Exception as e:
            logger.error(f"❌ Unexpected error during API request to {url}: {e}")
            return 500, {"error": "Unexpected error", "details": str(e)}

    async def login(self, nd: str, password: str) -> dict:
        # UPDATED: Endpoint and added Basic auth header
        url = f"{self.base_url}/checkHeader/login"
        payload = {"nd": nd, "password": password, "lang": "fr"}
        headers = self._default_mobile_headers.copy()
        headers["authorization"] = self._login_basic_auth  # Add static Basic auth

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ Login successful for ND {nd}")
            return response_data
        else:
            logger.error(f"❌ Login failed for ND {nd}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "Login failed", "status": status}

    async def register(self, registration_data: dict) -> dict:
        url = f"{self.base_url}/auth/register"
        headers = self._default_mobile_headers.copy()
        required = ["nd", "ncli", "mobile", "email", "password", "password_confirmation", "lang"]
        payload = {
            "nd": registration_data.get('nd'),
            "ncli": registration_data.get('ncli'),
            "mobile": registration_data.get('mobile'),
            "email": registration_data.get('email'),
            "password": registration_data.get('password1'),
            "password_confirmation": registration_data.get('password2'),
            "lang": registration_data.get('lang', 'fr')
        }
        if not all(payload.get(k) for k in required if k != 'lang'):
            logger.error(f"❌ Registration failed: Missing required fields. Provided: {registration_data.keys()}")
            return {"error": "بيانات التسجيل غير مكتملة.", "code": "APP_VALIDATION_ERROR"}

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ Registration initiated for ND {payload['nd']}")
            return response_data
        else:
            logger.error(f"❌ Registration failed for ND {payload['nd']}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "Registration failed", "status": status}

    async def confirm_register(self, confirmation_data: dict) -> dict:
        url = f"{self.base_url}/auth/confirmRegister"
        headers = self._default_mobile_headers.copy()
        payload = {
            "nd": confirmation_data.get('nd'),
            "otp": confirmation_data.get('otp')
        }
        if not payload['nd'] or not payload['otp']:
            logger.error("❌ Confirm registration failed: Missing ND or OTP.")
            return {"error": "ND أو OTP مفقود.", "code": "APP_VALIDATION_ERROR"}

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ Registration confirmed for ND {payload['nd']}")
            return response_data
        else:
            logger.error(f"❌ Confirm registration failed for ND {payload['nd']}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "Confirm registration failed", "status": status}

    async def get_account_info(self, token: str) -> dict:
        # UPDATED: Endpoint path
        url = f"{self.base_url}/compte"
        headers = self._default_mobile_headers.copy()
        headers["Authorization"] = f"Bearer {token}"

        status, response_data = await self._request("GET", url, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info("✅ Account info retrieved successfully.")
            return response_data
        elif status == 401:
            logger.warning("❌ Account info retrieval failed: Unauthorized (Token expired or invalid?).")
            return {"error": "Unauthorized", "status": status, "message": "جلسة غير صالحة أو منتهية الصلاحية. يرجى تسجيل الدخول مرة أخرى."}
        else:
            logger.error(f"❌ Failed to retrieve account info: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "Failed to retrieve account info", "status": status}

    async def check_nd_fact(self, nd: str) -> dict:
        url = f"{self.base_url}/epay/checkNdFact"
        payload = {"nd": nd, "nfact": "", "service": "Internet"}
        headers = self._default_mobile_headers.copy()

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ ND Fact check successful for ND {nd}")
            return response_data
        else:
            logger.error(f"❌ ND Fact check failed for ND {nd}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "ND Fact check failed", "status": status}

    async def check_nd_lte(self, nd: str) -> dict:
        url = f"{self.base_url}/epay/checkNdLte"
        payload = {"nd": nd}
        headers = self._default_mobile_headers.copy()

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ ND LTE check successful for ND {nd}")
            return response_data
        else:
            logger.error(f"❌ ND LTE check failed for ND {nd}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "ND LTE check failed", "status": status}

    async def use_voucher_lte(self, nd: str, ncli: str, voucher: str, type1: str, ip: str = "0.0.0.0") -> dict:
        url = f"{self.base_url}/epay/voucherLte"
        payload = {
            "nd": nd,
            "ncli": ncli,
            "type": type1,
            "voucher": voucher,
            "ip": ip
        }
        headers = self._default_mobile_headers.copy()

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ LTE Voucher used successfully for ND {nd}")
            return response_data
        else:
            logger.error(f"❌ LTE Voucher usage failed for ND {nd}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "LTE Voucher usage failed", "status": status}

    async def use_voucher(self, nd: str, ncli: str, voucher: str, account_type: str = "FTTH", ip: str = "0.0.0.0") -> dict:
        url = f"{self.base_url}/epay/voucherAdsl"
        payload = {
            "nd": nd,
            "ncli": ncli,
            "type": account_type,
            "voucher": voucher,
            "ip": ip
        }
        headers = self._default_mobile_headers.copy()

        status, response_data = await self._request("POST", url, json=payload, headers=headers)

        if status == 200 and isinstance(response_data, dict):
            logger.info(f"✅ ADSL/FTTH Voucher used successfully for ND {nd}")
            return response_data
        else:
            logger.error(f"❌ ADSL/FTTH Voucher usage failed for ND {nd}: Status {status}, Response: {response_data}")
            return response_data if isinstance(response_data, dict) else {"error": "ADSL/FTTH Voucher usage failed", "status": status}

    async def retrieve_ncli(self, phone_number: str) -> dict:
        """Retrieves NCLI for ADSL/FTTH using the paiement endpoint."""
        paiement_url = f"{self.paiement_url}/internet_recharge.php"
        payload = f"validerADSLco20=Confirmer&ndco20={phone_number}&"
        headers = self._default_paiement_headers.copy()

        status, response_data = await self._request("POST", paiement_url, data=payload, headers=headers)

        if status == 200 and isinstance(response_data, str):
            try:
                clean_text = response_data.lstrip('\ufeff').strip()
                json_response = json.loads(clean_text)
                logger.info(f"✅ NCLI (ADSL/FTTH) retrieval processed for ND {phone_number}. Success: {json_response.get('succes')}")
                if json_response.get("succes") == "1":
                    json_response['success'] = True
                else:
                    json_response['success'] = False
                json_response['response_text'] = clean_text
                return json_response
            except json.JSONDecodeError as e:
                logger.error(f"❌ Failed to parse JSON from ADSL/FTTH NCLI response: {e}. Raw: {response_data}")
                return {"success": False, "error": "Invalid JSON response from server", "response_text": response_data}
        elif status == 200 and isinstance(response_data, dict):
            logger.warning(f"⚠️ Unexpected dict response for ADSL/FTTH NCLI: {response_data}")
            response_data['success'] = response_data.get('succes') == "1"
            return response_data
        else:
            logger.error(f"❌ NCLI (ADSL/FTTH) retrieval failed for ND {phone_number}: Status {status}, Response: {response_data}")
            error_payload = response_data if isinstance(response_data, dict) else {"error": "NCLI retrieval failed", "response_text": str(response_data)}
            error_payload['success'] = False
            error_payload['status'] = status
            return error_payload

    async def retrieve_ncli_4glte(self, phone_number: str) -> dict:
        """Retrieves NCLI for 4G LTE using the paiement endpoint."""
        paiement_url = f"{self.paiement_url}/voucher_internet.php"
        payload = f"dahabiaco20=Confirmer&nd_4gco20={phone_number}&"
        headers = self._default_paiement_headers.copy()

        status, response_data = await self._request("POST", paiement_url, data=payload, headers=headers)

        if status == 200 and isinstance(response_data, str):
            try:
                clean_text = response_data.lstrip('\ufeff').strip()
                json_response = json.loads(clean_text)
                logger.info(f"✅ NCLI (4G LTE) retrieval processed for ND {phone_number}. Success: {json_response.get('succes')}")
                if json_response.get("succes") == "1":
                    json_response['success'] = True
                else:
                    json_response['success'] = False
                json_response['response_text'] = clean_text
                return json_response
            except json.JSONDecodeError as e:
                logger.error(f"❌ Failed to parse JSON from 4G LTE NCLI response: {e}. Raw: {response_data}")
                return {"success": False, "error": "Invalid JSON response from server", "response_text": response_data}
        elif status == 200 and isinstance(response_data, dict):
            logger.warning(f"⚠️ Unexpected dict response for 4G LTE NCLI: {response_data}")
            response_data['success'] = response_data.get('succes') == "1"
            return response_data
        else:
            logger.error(f"❌ NCLI (4G LTE) retrieval failed for ND {phone_number}: Status {status}, Response: {response_data}")
            error_payload = response_data if isinstance(response_data, dict) else {"error": "NCLI retrieval failed", "response_text": str(response_data)}
            error_payload['success'] = False
            error_payload['status'] = status
            return error_payload

# --- Telegram Handler Functions ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Sends the welcome message and main menu."""
    logger.info(f"User {update.effective_user.id} started the bot.")
    is_logged_in = 'token' in context.user_data
    user_name = update.effective_user.first_name

    welcome_message = (
        f"👋 مرحبًا بك يا {user_name} في بوت خدمات الجزائر تيليكوم!\n\n"
        "*✨ الخدمات المتاحة: ✨*\n"
        "• إدارة حسابك (ADSL/Fibre)\n"
        "• التحقق من الفواتير والرصيد\n"
        "• شحن الرصيد (ADSL/Fibre/4G LTE)\n"
        "• استرجاع رقم الزبون (NCLI)\n"
        "• تسجيل حساب جديد (ADSL/Fibre)\n\n"
        "📱 يرجى اختيار الخدمة المطلوبة:"
    )
    keyboard = get_main_menu_keyboard(is_logged_in)
    await update.message.reply_text(welcome_message, parse_mode="Markdown", reply_markup=keyboard)
    return ConversationStates.MAIN_MENU.value

async def help_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Displays the help menu."""
    query = update.callback_query
    await query.answer()
    help_text = (
        "*❓ قائمة المساعدة ❓*\n\n"
        "هذا البوت يساعدك في الوصول إلى خدمات الجزائر تيليكوم:\n\n"
        "• *تسجيل الدخول*: للوصول لمعلومات حساب ADSL/Fibre.\n"
        "• *تسجيل حساب*: لإنشاء حساب جديد لـ ADSL/Fibre.\n"
        "• *تحقق من الفواتير*: لعرض الرصيد لرقم ADSL/Fibre.\n"
        "• *الحصول على NCLI*: استرجاع رقم الزبون لـ ADSL/Fibre أو 4G LTE.\n"
        "• *شحن بالقسيمة*: لشحن حساب ADSL/Fibre أو 4G LTE باستخدام قسائم التعبئة.\n\n"
        "ℹ️ _بعض العمليات مثل شحن ADSL/Fibre تتطلب تسجيل الدخول أولاً._\n"
        "⬅️ استخدم زر 'العودة' للرجوع للقائمة السابقة."
    )
    keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
    if query.message:
        await query.edit_message_text(help_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.effective_message.reply_text(help_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationStates.MAIN_MENU.value

# --- Login Flow ---
async def login_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Login option selected.")
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🔑 يرجى إدخال رقم الهاتف الثابت (ND) الخاص بـ ADSL/Fibre:")
    return ConversationStates.LOGIN_ND.value

async def login_nd_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd = update.message.text.strip()
    if not nd.isdigit() or len(nd) < 9:
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم ثابت صحيح (مثل 021xxxxxx أو 031xxxxxx).")
        return ConversationStates.LOGIN_ND.value

    logger.info(f"Received ND for login: {nd}")
    context.user_data['login_nd'] = nd
    await update.message.reply_text("🔒 يرجى إدخال كلمة المرور:")
    return ConversationStates.LOGIN_PASSWORD.value

async def login_password_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    password = update.message.text
    nd = context.user_data.get('login_nd')

    try:
        await update.message.delete()
        await context.bot.send_message(chat_id=update.effective_chat.id, text="⏳ جار تسجيل الدخول...")
    except Exception as e:
        logger.warning(f"Could not delete password message: {e}")
        await update.message.reply_text("⏳ جار تسجيل الدخول...")

    if not nd:
        await update.effective_message.reply_text("⚠️ حدث خطأ. يرجى البدء من جديد /start")
        return ConversationHandler.END

    logger.info(f"Received password for login (ND: {nd}).")

    async with APIClient(API_URL, PAIEMENT_URL) as api_client:
        login_response = await api_client.login(nd, password)

    # UPDATED: Fix token and data extraction for new API response structure
    token = login_response.get("authorisation", {}).get("token")
    user_data = login_response.get("data", {})

    if token and user_data:
        context.user_data['token'] = token
        context.user_data['user_info'] = user_data
        context.user_data['nd'] = user_data.get('nd', nd)
        # UPDATED: Don't set ncli from login, will get it from account info

        logger.info(f"Login successful for user {update.effective_user.id}, ND {nd}.")

        async with APIClient(API_URL, PAIEMENT_URL) as api_client:
            account_info = await api_client.get_account_info(token)
            if account_info and 'error' not in account_info:
                context.user_data['account_info'] = account_info
                # UPDATED: Fix extraction for flat structure
                detailed_info = account_info
                context.user_data['ncli'] = detailed_info.get('ncli')
                context.user_data['account_type'] = detailed_info.get('type1', 'FTTH')
            else:
                logger.warning(f"Failed to fetch detailed account info after login for ND {nd}.")
                context.user_data['account_type'] = 'FTTH'

        welcome_back_message = (
            f"✅ تم تسجيل الدخول بنجاح!\n\n"
            f"👋 أهلاً بعودتك {user_data.get('prenom', '')}!\n"
            "اختر أحد الخيارات:"
        )
        keyboard = get_main_menu_keyboard(is_logged_in=True)
        await update.effective_message.reply_text(welcome_back_message, reply_markup=keyboard)
        return ConversationStates.MAIN_MENU.value
    else:
        error_message = login_response.get("message", "فشل تسجيل الدخول. تأكد من رقم الهاتف وكلمة المرور.")
        logger.warning(f"Login failed for user {update.effective_user.id}, ND {nd}. Reason: {error_message}")
        await update.effective_message.reply_text(f"❌ {error_message}")
        await start(update, context)
        return ConversationStates.MAIN_MENU.value

# --- Bill Check Flow (ND Fact) ---
async def nd_fact_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Check Bills (ND Fact) option selected.")
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🧾 يرجى إدخال رقم الهاتف الثابت (ADSL/Fibre) للتحقق:")
    return ConversationStates.ND_FACT_INPUT.value

async def nd_fact_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd = update.message.text.strip()
    if not nd.isdigit() or len(nd) < 9:
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم ثابت صحيح.")
        return ConversationStates.ND_FACT_INPUT.value

    logger.info(f"Received ND for bill check: {nd}")
    await update.message.reply_text("⏳ جار التحقق من معلومات الرقم...")

    async with APIClient(API_URL, PAIEMENT_URL) as api_client:
        response = await api_client.check_nd_fact(nd)

    info_text = await format_nd_fact_info(response)
    keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
    await update.message.reply_text(info_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationStates.MAIN_MENU.value

# --- Voucher Recharge Flow (ADSL/FTTH) ---
async def recharge_voucher_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Recharge ADSL/FTTH via Voucher option selected.")
    query = update.callback_query
    await query.answer()

    if 'token' not in context.user_data or 'ncli' not in context.user_data:
        await query.edit_message_text(
            "⚠️ هذه الخدمة تتطلب تسجيل الدخول أولاً للحصول على رقم الزبون (NCLI).\n"
            "يرجى تسجيل الدخول ثم المحاولة مرة أخرى.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔑 تسجيل الدخول", callback_data="login")],
                [InlineKeyboardButton("⬅️ القائمة الرئيسية", callback_data="main_menu")]
            ])
        )
        return ConversationStates.MAIN_MENU.value

    nd = context.user_data.get('nd')
    if nd:
        context.user_data['voucher_recharge_nd'] = nd
        await query.edit_message_text(f"💳 لشحن الرقم `{nd}`، يرجى إدخال رمز القسيمة (16 رقم):")
        return ConversationStates.VOUCHER_CODE_INPUT.value
    else:
        await query.edit_message_text("💳 يرجى إدخال رقم الهاتف الثابت (ADSL/Fibre) للشحن:")
        return ConversationStates.VOUCHER_ND_INPUT.value

async def recharge_voucher_nd_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd = update.message.text.strip()
    if not nd.isdigit() or len(nd) < 9:
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم ثابت صحيح.")
        return ConversationStates.VOUCHER_ND_INPUT.value

    logger.info(f"Received ND for ADSL/FTTH voucher recharge: {nd}")
    context.user_data['voucher_recharge_nd'] = nd
    await update.message.reply_text("🔢 يرجى إدخال رمز القسيمة (16 رقم):")
    return ConversationStates.VOUCHER_CODE_INPUT.value

async def recharge_voucher_code_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    voucher_code = update.message.text.strip()
    if not voucher_code.isdigit() or len(voucher_code) != 16:
        await update.message.reply_text("⚠️ رمز القسيمة غير صالح. يجب أن يتكون من 16 رقمًا.")
        return ConversationStates.VOUCHER_CODE_INPUT.value

    logger.info(f"Received ADSL/FTTH voucher code: {'*' * 12}{voucher_code[-4:]}")

    nd = context.user_data.get('voucher_recharge_nd')
    ncli = context.user_data.get('ncli')
    account_type = context.user_data.get('account_type', 'FTTH')

    if not nd or not ncli:
        logger.error("Error during ADSL/FTTH voucher: ND or NCLI missing from context.")
        await update.message.reply_text(
            "❌ خطأ: لم يتم العثور على رقم الهاتف أو رقم الزبون. يرجى تسجيل الدخول أولاً والمحاولة مرة أخرى.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ القائمة الرئيسية", callback_data="main_menu")]])
        )
        return ConversationStates.MAIN_MENU.value

    await update.message.reply_text(f"⏳ جار شحن الرقم `{nd}` باستخدام القسيمة...")

    async with APIClient(API_URL, PAIEMENT_URL) as api_client:
        response = await api_client.use_voucher(nd, ncli, voucher_code, account_type)

    info_text = await format_voucher_response(response)
    keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
    await update.message.reply_text(info_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    context.user_data.pop('voucher_recharge_nd', None)
    return ConversationStates.MAIN_MENU.value

# --- Voucher Recharge Flow (4G LTE) ---
async def recharge_voucher_lte_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Recharge LTE via Voucher option selected.")
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("📶 يرجى إدخال رقم شريحة 4G LTE للشحن:")
    return ConversationStates.VOUCHER_LTE_ND_INPUT.value

async def recharge_voucher_lte_nd_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd_lte = update.message.text.strip()
    if not nd_lte.isdigit() or len(nd_lte) != 10 or not nd_lte.startswith('0'):
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم شريحة 4G LTE الصحيح (10 أرقام يبدأ بـ 0).")
        return ConversationStates.VOUCHER_LTE_ND_INPUT.value

    logger.info(f"Received ND for LTE voucher recharge: {nd_lte}")
    context.user_data['voucher_lte_recharge_nd'] = nd_lte
    await update.message.reply_text("🔢 يرجى إدخال رمز قسيمة LTE (16 رقم):")
    return ConversationStates.VOUCHER_LTE_CODE_INPUT.value

async def recharge_voucher_lte_code_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    voucher_code_lte = update.message.text.strip()
    if not voucher_code_lte.isdigit() or len(voucher_code_lte) != 16:
        await update.message.reply_text("⚠️ رمز القسيمة غير صالح. يجب أن يتكون من 16 رقمًا.")
        return ConversationStates.VOUCHER_LTE_CODE_INPUT.value

    logger.info(f"Received LTE voucher code: {'*' * 12}{voucher_code_lte[-4:]}")

    nd_lte = context.user_data.get('voucher_lte_recharge_nd')
    if not nd_lte:
        logger.error("Error during LTE voucher: ND missing from context.")
        await update.message.reply_text(
            "❌ خطأ: لم يتم العثور على رقم الهاتف. يرجى البدء من جديد.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ القائمة الرئيسية", callback_data="main_menu")]])
        )
        return ConversationStates.MAIN_MENU.value

    await update.message.reply_text(f"⏳ جار التحقق من رقم LTE `{nd_lte}` وشحن القسيمة...")

    async with APIClient(API_URL, PAIEMENT_URL) as api_client:
        check_lte_response = await api_client.check_nd_lte(nd_lte)

        if check_lte_response and str(check_lte_response.get('code')) == '0':
            type1 = check_lte_response.get('type1')
            ncli_lte = check_lte_response.get('ncli')

            if not ncli_lte or not type1:
                logger.error(f"LTE check for {nd_lte} successful but missing NCLI or Type1: {check_lte_response}")
                await update.message.reply_text(f"❌ فشل التحقق من تفاصيل رقم LTE `{nd_lte}`. لا يمكن المتابعة.")
                keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
                await update.message.reply_text("يرجى التأكد من الرقم والمحاولة مرة أخرى.", reply_markup=InlineKeyboardMarkup(keyboard))
                context.user_data.pop('voucher_lte_recharge_nd', None)
                return ConversationStates.MAIN_MENU.value

            logger.info(f"Attempting LTE voucher recharge for ND {nd_lte}, NCLI {ncli_lte}, Type {type1}")
            recharge_response = await api_client.use_voucher_lte(nd_lte, ncli_lte, voucher_code_lte, type1)
            info_text = await format_voucher_response(recharge_response)
        else:
            error_message = check_lte_response.get('message', f"فشل التحقق من رقم LTE {nd_lte}.") if check_lte_response else f"فشل التحقق من رقم LTE {nd_lte}."
            logger.error(f"LTE Check failed for {nd_lte}: {check_lte_response}")
            info_text = f"❌ {error_message}"

    keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
    await update.message.reply_text(info_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    context.user_data.pop('voucher_lte_recharge_nd', None)
    return ConversationStates.MAIN_MENU.value

# --- Get NCLI Flow (ADSL/Fibre) ---
async def get_ncli_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Get NCLI (ADSL/Fibre) option selected.")
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🆔 يرجى إدخال رقم الهاتف الثابت (ADSL/Fibre) لاسترجاع رقم الزبون (NCLI):")
    return ConversationStates.GET_NCLI_INPUT.value

async def get_ncli_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd = update.message.text.strip()
    if not nd.isdigit() or len(nd) < 9:
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم ثابت صحيح.")
        return ConversationStates.GET_NCLI_INPUT.value

    logger.info(f"Received ND for NCLI retrieval (ADSL/Fibre): {nd}")
    await update.message.reply_text(f"⏳ جار استرجاع رقم الزبون (NCLI) للرقم `{nd}`...")

    async with APIClient(API_URL, PAIEMENT_URL) as api_client:
        ncli_data = await api_client.retrieve_ncli(nd)

    keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
    if ncli_data.get('success'):
        ncli = ncli_data.get('ncli', 'غير متوفر')
        info_text = await format_ncli_response(ncli)
        await update.message.reply_text(info_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        error_message = ncli_data.get('error', 'فشل في استرجاع رقم الزبون.')
        response_text = ncli_data.get('response_text', '')
        logger.error(f"NCLI (ADSL/Fibre) retrieval failed for {nd}: {error_message}. Raw: {response_text}")
        await update.message.reply_text(
            f"❌ {error_message}\n"
            f"_(السبب المحتمل: الرقم غير موجود أو خطأ في الخدمة)_",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    return ConversationStates.MAIN_MENU.value

# --- Get NCLI Flow (4G LTE) ---
async def get_ncli_4glte_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Get NCLI (4G LTE) option selected.")
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("🆔 يرجى إدخال رقم شريحة 4G LTE لاسترجاع رقم الزبون (NCLI):")
    return ConversationStates.GET_NCLI_4GLTE_INPUT.value

async def get_ncli_4glte_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd_4glte = update.message.text.strip()
    if not nd_4glte.isdigit() or len(nd_4glte) != 10 or not nd_4glte.startswith('0'):
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم شريحة 4G LTE الصحيح.")
        return ConversationStates.GET_NCLI_4GLTE_INPUT.value

    logger.info(f"Received ND for NCLI retrieval (4G LTE): {nd_4glte}")
    await update.message.reply_text(f"⏳ جار استرجاع رقم الزبون (NCLI) للرقم `{nd_4glte}`...")

    async with APIClient(API_URL, PAIEMENT_URL) as api_client:
        ncli_4glte_data = await api_client.retrieve_ncli_4glte(nd_4glte)

    keyboard = [[InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu")]]
    if ncli_4glte_data.get('success'):
        ncli_4glte = ncli_4glte_data.get('ncli', 'غير متوفر')
        info_text = await format_ncli_response(ncli_4glte)
        await update.message.reply_text(info_text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        error_message = ncli_4glte_data.get('error', 'فشل في استرجاع رقم الزبون 4G LTE.')
        response_text = ncli_4glte_data.get('response_text', '')
        logger.error(f"NCLI (4G LTE) retrieval failed for {nd_4glte}: {error_message}. Raw: {response_text}")
        await update.message.reply_text(
            f"❌ {error_message}\n"
            f"_(السبب المحتمل: الرقم غير موجود أو خطأ في الخدمة)_",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    return ConversationStates.MAIN_MENU.value

# --- Registration Flow ---
async def register_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    logger.info("Register option selected.")
    query = update.callback_query
    await query.answer()
    for key in list(context.user_data.keys()):
        if key.startswith('register_'):
            del context.user_data[key]
    await query.edit_message_text("📝 **تسجيل حساب جديد (ADSL/Fibre)**\n\n"
                                  "يرجى إدخال رقم الهاتف الثابت (ND):")
    return ConversationStates.REGISTER_ND_INPUT.value

async def register_nd_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    nd = update.message.text.strip()
    if not nd.isdigit() or len(nd) < 9:
        await update.message.reply_text("⚠️ رقم الهاتف غير صالح. يرجى إدخال رقم ثابت صحيح.")
        return ConversationStates.REGISTER_ND_INPUT.value
    logger.info(f"Registration Step 1: Received ND {nd}")
    context.user_data['register_nd'] = nd
    await update.message.reply_text("🆔 يرجى إدخال رقم الزبون (NCLI) الخاص بهذا الرقم.\n"
                                  "_(يمكنك الحصول عليه من الفاتورة أو باستخدام خيار 'الحصول على NCLI' في القائمة)_")
    return ConversationStates.REGISTER_NCLI_INPUT.value

async def register_ncli_input_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    ncli = update.message.text.strip()
    if not ncli.isdigit() or len(ncli) < 5:
        await update.message.reply_text("⚠️ رقم الزبون (NCLI) غير صالح. يرجى إدخال رقم صحيح.")
        return ConversationStates.REGISTER_NCLI_INPUT.value
    logger.info("Registration Step 2: Received NCLI")
    context.user_data['register_ncli'] = ncli
    await update.message.reply_text("📱 يرجى إدخال رقم الهاتف المحمول الخاص بك (سيستخدم لاستلام رمز OTP):")
    return ConversationStates.REGISTER_MOBILE_INPUT.value

async def register_mobile_input_handler(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
