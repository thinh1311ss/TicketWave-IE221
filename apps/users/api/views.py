from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import viewsets,generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.common.permissions import IsAdmin
from apps.users.models import User
from .serializers import RegisterSerializer, AdminUserSerializer, MeSerializer, LoginSerializer

DEMO_EMAIL_DOMAIN = '@demo.ticketwave.invalid'
FIXED_DEMO_EMAIL_DOMAIN = '@ticketwave.local'
PROTECTED_DEMO_USERNAMES = frozenset({'tw_admin', 'tw_org01', 'tw_org02', 'tw_org03'})
PROTECTED_FIXED_USERNAMES = frozenset({'admin', 'organizer'})


def is_protected_demo_account(user):
    """Protect seeded Admin and Organizer demo accounts from API edits or deletion."""
    if not user:
        return False
    email = user.email or ''
    return (
        (user.username in PROTECTED_DEMO_USERNAMES and email.endswith(DEMO_EMAIL_DOMAIN))
        or (user.username in PROTECTED_FIXED_USERNAMES and email.endswith(FIXED_DEMO_EMAIL_DOMAIN))
    )


@extend_schema(
    tags=['Auth'],
    summary='Đăng ký tài khoản khách hàng',
    description='Chỉ cho phép tạo mới tài khoản với vai trò Customer (không tạo được Organizer/Admin qua API này). Khuyến nghị tạo tài khoản mới khi test.',
    examples=[
        OpenApiExample(
            'Đăng ký Customer mẫu',
            value={
                'username': 'khach_test_01',
                'email': 'khach_test_01@example.com',
                'password': 'StrongPassword!123',
                'first_name': 'An',
                'last_name': 'Nguyễn',
                'phone_number': '0901234567',
            },
            request_only=True,
        ),
    ],
)
class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

@extend_schema(
    tags=['Auth'],
    summary='Đăng nhập lấy JWT token',
    description='Trả về cặp access token (60 phút) và refresh token (7 ngày).',
    examples=[
        OpenApiExample(
            'Đăng nhập mẫu',
            value={'username': 'tw_customer01', 'password': '<xem TicketWave_Demo.private.txt>'},
            request_only=True,
        ),
    ],
)
class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

@extend_schema(
    tags=['Auth'],
    summary='Làm mới access token',
    description='Dùng refresh token còn hạn để lấy access token mới.',
)
class RefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    throttle_scope = 'auth'

@extend_schema(tags=['Auth'])
@extend_schema_view(
    get=extend_schema(
        summary='Xem hồ sơ cá nhân',
        description='Trả về thông tin tài khoản đang đăng nhập.',
    ),
    put=extend_schema(
        summary='Cập nhật toàn bộ hồ sơ cá nhân',
        description='Cập nhật thông tin tài khoản hiện tại (không đổi được id, username, role). Bị chặn (403) với tài khoản Organizer/Admin mẫu dùng chung (tw_admin, tw_org*, admin, organizer).',
    ),
    patch=extend_schema(
        summary='Cập nhật một phần hồ sơ cá nhân',
        description='Cập nhật một vài trường của tài khoản hiện tại (không đổi được id, username, role). Bị chặn (403) với tài khoản Organizer/Admin mẫu dùng chung (tw_admin, tw_org*).',
    ),
)
class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = MeSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def update(self, request, *args, **kwargs):
        if is_protected_demo_account(request.user):
            raise PermissionDenied(
                'Tài khoản Organizer/Admin mẫu dùng chung không được phép chỉnh sửa thông tin.'
            )
        return super().update(request, *args, **kwargs)

@extend_schema(tags=['Users'])
@extend_schema_view(
    list=extend_schema(
        summary='Lấy danh sách người dùng',
        description='Chỉ Admin.',
    ),
    create=extend_schema(
        summary='Tạo tài khoản người dùng',
        description='Chỉ Admin. Bắt buộc truyền mật khẩu khi tạo mới.',
        examples=[
            OpenApiExample(
                'Tạo Customer thử nghiệm',
                value={
                    'username': 'user_demo_new',
                    'email': 'user_demo_new@example.com',
                    'password': 'StrongPassword!123',
                    'first_name': 'Bình',
                    'last_name': 'Trần',
                    'phone_number': '0912345678',
                    'role': 'Customer',
                    'is_active': True,
                },
                request_only=True,
            ),
        ],
    ),
    retrieve=extend_schema(
        summary='Xem chi tiết người dùng',
        description='Chỉ Admin.',
    ),
    update=extend_schema(
        summary='Cập nhật toàn bộ người dùng',
        description='Chỉ Admin. Bỏ qua trường password nếu không đổi mật khẩu. Bị chặn (403) với tài khoản Organizer/Admin mẫu (tw_admin, tw_org*, admin, organizer).',
    ),
    partial_update=extend_schema(
        summary='Cập nhật một phần người dùng',
        description='Chỉ Admin. Bỏ qua trường password nếu không đổi mật khẩu. Bị chặn (403) với tài khoản Organizer/Admin mẫu (tw_admin, tw_org*, admin, organizer).',
    ),
    destroy=extend_schema(
        summary='Xóa người dùng',
        description='Chỉ Admin. Trả 409 nếu tài khoản đang gắn với sự kiện hoặc đơn hàng. Bị chặn (403) với tài khoản Organizer/Admin mẫu (tw_admin, tw_org*, admin, organizer).',
    ),
)
class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all().order_by('id')
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdmin]

    def update(self, request, *args, **kwargs):
        if is_protected_demo_account(self.get_object()):
            raise PermissionDenied(
                'Tài khoản Organizer/Admin mẫu dùng chung không được phép chỉnh sửa thông tin.'
            )
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        if is_protected_demo_account(self.get_object()):
            raise PermissionDenied(
                'Tài khoản Organizer/Admin mẫu dùng chung không được phép xóa.'
            )
        return super().destroy(request, *args, **kwargs)
