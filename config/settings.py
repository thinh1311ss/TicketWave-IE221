"""Local development settings for TicketWave."""
from datetime import timedelta
from pathlib import Path

import environ

from .integration import missing_modules


BASE_DIR = Path(__file__).resolve().parent.parent
env = environ.Env()
env.read_env(BASE_DIR / '.env')
SECRET_KEY = env('SECRET_KEY')
DEBUG = env.bool('DEBUG', default=False)
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['127.0.0.1', 'localhost', '[::1]'])

INSTALLED_APPS = [
    'jazzmin',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'drf_spectacular',
]

MISSING_MODULES = missing_modules()
if not MISSING_MODULES:
    INSTALLED_APPS += ['apps.users', 'apps.events', 'apps.orders', 'apps.tickets']
    AUTH_USER_MODEL = 'users.User'

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# Keep the project database untouched until the custom user model is available.
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:' if MISSING_MODULES else BASE_DIR / 'db.sqlite3',
        'OPTIONS': {'transaction_mode': 'IMMEDIATE', 'timeout': 5},
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Ho_Chi_Minh'
USE_I18N = True
USE_TZ = True
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

JAZZMIN_SETTINGS = {
    'site_title': 'TicketWave Admin',
    'site_header': 'TicketWave',
    'site_brand': 'TicketWave',
}

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': '120/min',
        'user': '300/min',
        'auth': '30/min',
        'check_in': '60/min',
    },
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}
if not MISSING_MODULES:
    REST_FRAMEWORK['EXCEPTION_HANDLER'] = 'apps.common.exceptions.api_exception_handler'

SPECTACULAR_SETTINGS = {
    'TITLE': 'TicketWave Concert Booking API',
    'VERSION': '1.0.0',
    'DESCRIPTION': (
        'API backend cho hệ thống đặt vé đêm nhạc **TicketWave** (giá tính bằng **VND**).\n\n'
        '### Xác thực (JWT)\n'
        '1. Gọi `POST /api/v1/auth/login/` để lấy cặp `access` (60 phút) và `refresh` (7 ngày).\n'
        '2. Bấm nút **Authorize** ở góc trên bên phải và dán `access` token.\n\n'
        '### Vai trò người dùng\n'
        '| Vai trò | Quyền chính |\n'
        '| --- | --- |\n'
        '| **Customer** | Xem sự kiện công khai, đặt vé, thanh toán, hủy đơn chờ và xem vé cá nhân. |\n'
        '| **Organizer** | Quản lý sự kiện và hạng vé của mình, xem thống kê doanh thu và check-in vé sự kiện mình tạo. |\n'
        '| **Admin** | Quản trị toàn bộ người dùng, địa điểm, nghệ sĩ, sự kiện, hạng vé, mã giảm giá, đơn hàng và thống kê. |\n\n'
        '### Dữ liệu thật, tài khoản mẫu & cơ chế seed\n'
        '- Mọi thao tác trên Swagger tác động **trực tiếp vào cơ sở dữ liệu thật của dự án** (`db.sqlite3`).\n'
        '- Dữ liệu nền được seed **1 lần duy nhất** (idempotent) khi chạy `start_server.ps1` (`migrate` + `seed_data`), '
        '**không** tự reset mỗi khi user mở Swagger để tránh mất dữ liệu người khác đang test.\n'
        '- Đăng ký công khai (`POST /api/v1/auth/register/`) **chỉ cho phép tạo mới tài khoản `Customer`**.\n'
        '- Các tài khoản **Admin** (`tw_admin`) và **Organizer** (`tw_org01`–`tw_org03`) mẫu là **tài khoản thật trong DB** '
        'và đã được **khóa bảo vệ ở tầng API** (trả `403` nếu gọi `PUT`/`PATCH`/`DELETE` sửa hoặc xóa). '
        'Mật khẩu lưu cục bộ trong `TicketWave_Demo.private.txt` (không commit lên git).\n'
        '- Khi test luồng khách hàng hoặc test sửa/xóa tài khoản, hãy tự đăng ký tài khoản `Customer` mới.\n\n'
        '### Tài khoản mẫu (mật khẩu lưu riêng trong `TicketWave_Demo.private.txt`)\n'
        '> **Không công khai mật khẩu trên Swagger** vì đây là tài khoản thật trong DB (`tw_admin` có quyền superuser) '
        'và `config/settings.py` được đưa lên git.\n\n'
        '| Username | Vai trò | Phạm vi sự kiện / Ghi chú |\n'
        '| --- | --- | --- |\n'
        '| `tw_admin` | **Admin** (`is_staff`, `is_superuser`) | Toàn hệ thống & `/admin/` — **khóa sửa/xóa (403)** |\n'
        '| `tw_org01` | **Organizer** | Sự kiện ID `1`, `4`, `7` (chưa mở bán), `10` (`Cancelled`) — **khóa sửa/xóa (403)** |\n'
        '| `tw_org02` | **Organizer** | Sự kiện ID `2`, `5`, `8` (`Draft`) — **khóa sửa/xóa (403)** |\n'
        '| `tw_org03` | **Organizer** | Sự kiện ID `3`, `6`, `9` (`Ended`) — **khóa sửa/xóa (403)** |\n'
        '| `tw_customer01`–`tw_customer10` | **Customer** | Khuyến nghị tự đăng ký tài khoản `Customer` mới qua `POST /api/v1/auth/register/` |\n\n'
        '### Dữ liệu mẫu có sẵn để test ngay\n'
        '| Nhóm dữ liệu | Giá trị mẫu | Gợi ý test |\n'
        '| --- | --- | --- |\n'
        '| **Sự kiện đang mở bán** | ID `1`–`6` (`Published`) | Xem chi tiết, lọc `ticket-types/?event=1`, tạo đơn giữ vé |\n'
        '| **Sự kiện đặc biệt** | ID `7` (chưa mở bán), `8` (`Draft` - `tw_org02`), `9` (`Ended`), `10` (`Cancelled`) | Test phân quyền và các case lỗi `400`/`404` |\n'
        '| **Hạng vé sự kiện 1** | ID `1` (Phổ thông 100k), `2` (Ưu tiên 180k), `3` (VIP 250k) | Đã có sẵn trong ví dụ mẫu của `POST /api/v1/orders/` |\n'
        '| **Coupon hợp lệ** | `TEST10` (10%), `VIP20` (20%), `NHAC15` (15%) | Áp dụng khi đặt vé |\n'
        '| **Coupon lỗi** | `HETHAN25` (hết hạn), `TAMKHOA5` (tạm khóa) | Test lỗi `400 INVALID_COUPON` |\n'
        '| **Check-in & Thống kê** | Dùng mã vé trả về ở `tickets_issued` sau khi thanh toán; `stats/revenue/?event=1` | Chạy bằng `tw_org01` (với event 1) hoặc `tw_admin` |\n'
        '| **Test `DELETE`** | Tạo mới bản ghi rồi xóa bản ghi đó | Xóa Venue/Event/Coupon mẫu đã có đơn sẽ trả `409 Conflict` |\n\n'
        '### Luồng đặt vé nhanh\n'
        '`POST /api/v1/auth/register/` → `POST /api/v1/auth/login/` → **Authorize** → '
        '`GET /api/v1/events/` → `POST /api/v1/orders/` → `POST /api/v1/orders/{id}/pay/` '
        '→ `GET /api/v1/my-tickets/` → `POST /api/v1/tickets/check-in/`\n\n'
        '### Quy ước nghiệp vụ\n'
        '- Mỗi đơn tối đa **10 vé**, mỗi tài khoản giữ tối đa **3 đơn `pending` đồng thời**; tất cả hạng vé phải thuộc **cùng 1 sự kiện** đang `Published` và còn trong thời gian mở bán.\n'
        '- Đơn `pending` giữ vé và lượt coupon trong **10 phút** trước khi tự hết hạn.\n'
        '- Tiền tệ **VND**, giảm giá tính trên tổng tạm tính và làm tròn `ROUND_HALF_UP`.\n'
        '- Mã vé có dạng `TK` kèm 10 ký tự hex in hoa (ví dụ `TK012345ABCD`), chỉ check-in được **1 lần**.\n\n'
        '### Mã phản hồi lỗi thường gặp\n'
        '- `400` Dữ liệu không hợp lệ hoặc vi phạm quy tắc nghiệp vụ.\n'
        '- `401` Chưa đăng nhập hoặc JWT không hợp lệ/hết hạn.\n'
        '- `403` Không có quyền thực hiện thao tác (hoặc sửa/xóa tài khoản mẫu được bảo vệ).\n'
        '- `404` Không tìm thấy tài nguyên (hoặc không có quyền truy cập).\n'
        '- `409` Bản ghi đang được sử dụng nên không thể xóa.\n'
        '- `503` Cơ sở dữ liệu tạm thời bận, vui lòng thử lại.'
    ),
    'SERVE_INCLUDE_SCHEMA': False,
    'SCHEMA_PATH_PREFIX': r'/api/v[0-9]',
    'COMPONENT_SPLIT_REQUEST': True,
    'ENUM_NAME_OVERRIDES': {
        'EventStatusEnum': 'apps.events.models.Event.Status',
        'OrderStatusEnum': 'apps.orders.models.Order.Status',
        'TicketStatusEnum': 'apps.tickets.models.Ticket.Status',
    },
    'SWAGGER_UI_SETTINGS': {
        'deepLinking': True,
        'persistAuthorization': True,
        'filter': True,
        'displayRequestDuration': True,
        'tryItOutEnabled': True,
        'docExpansion': 'none',
        'defaultModelsExpandDepth': 0,
    },
    'TAGS': [
        {'name': 'Auth', 'description': 'Đăng ký, đăng nhập, làm mới token và thông tin tài khoản.'},
        {'name': 'Users', 'description': 'Quản trị tài khoản người dùng (chỉ Admin).'},
        {'name': 'Venues', 'description': 'Xem và quản lý địa điểm tổ chức.'},
        {'name': 'Artists', 'description': 'Xem và quản lý nghệ sĩ.'},
        {'name': 'Events', 'description': 'Xem và quản lý sự kiện.'},
        {'name': 'Ticket Types', 'description': 'Xem và quản lý hạng vé theo sự kiện.'},
        {'name': 'Coupons', 'description': 'Quản lý mã giảm giá (chỉ Admin).'},
        {'name': 'Orders', 'description': 'Tạo đơn giữ vé, thanh toán, hủy đơn và xem đơn hàng.'},
        {'name': 'Tickets', 'description': 'Xem vé cá nhân và check-in vé.'},
        {'name': 'Stats', 'description': 'Thống kê doanh thu và lượt check-in.'},
    ],
}
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=60),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
}

MAX_TICKETS_PER_ORDER = 10
MAX_PENDING_ORDERS_PER_USER = 3
ORDER_HOLD_MINUTES = 10
