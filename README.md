# TicketWave · IE221 · Nhóm 13

Backend đặt vé concert bằng Django REST Framework, SQLite và JWT. Repo này là nơi nhóm tích hợp mã TicketWave đã có. Migrations cho bốn ứng dụng đã được tạo sẵn cho **CSDL mới**.

## Phân công

| Thành viên | Nhánh | Phần tích hợp | Số file |
|---|---|---|---:|
| Nguyễn Phước Thịnh | `integrate/users-events` | Tài khoản, phân quyền, sự kiện, sức chứa và kiểm tra dữ liệu mẫu | 16 |
| Đỗ Tấn Tường | `integrate/orders-coupons` | Đơn hàng, giữ vé, mã giảm giá, tính tiền và tồn kho | 12 |
| Đinh Nguyễn Đức Tâm | `integrate/payment-tickets` | Thanh toán mô phỏng, vé, check-in, doanh thu và tạo dữ liệu mẫu | 11 |

Tường phụ trách `apps/orders/api/serializers.py`, `mixins.py` và `urls.py`. Tâm phụ trách trọn file `apps/orders/api/views.py`. Thịnh kiểm tra bộ dữ liệu do lệnh seed của Tâm tạo ra.

## Lịch tích hợp tháng 12/2026

| Ngày | Thịnh | Tường | Tâm |
|---|---|---|---|
| 17/12 | User, admin, quyền, lỗi API | Model đơn và mã, tính giá | Vé, admin, phát vé và check-in |
| 18/12 | Xác thực, model sự kiện, sức chứa | Giữ chỗ, hoàn kho, dọn đơn hết hạn | Thanh toán, API vé |
| 19/12 | API sự kiện và quản trị | Serializer, mixin, URL | View đơn, doanh thu, seed |
| 20/12 | Kiểm thử sức chứa và seed | Kiểm thử đơn hàng và đồng thời | Kiểm thử thanh toán và soát vé |
| 21/12 | Ghép nhánh và kiểm tra tài khoản | Đối chiếu đơn hàng và tồn kho | Xác minh thanh toán, vé và doanh thu |

Mỗi người dùng đúng gói ZIP và phiếu cá nhân được gửi riêng. Giữ cả hai file bên ngoài thư mục clone. Phiếu có khóa phát triển riêng. Khi tạo pull request, ghi rõ mã được chuyển từ TicketWave và mô tả các chỉnh sửa, kiểm thử thực tế.

## Cài đặt trên máy cá nhân

Sử dụng Python 3.14. Mỗi máy chỉ cần clone một lần.

```bash
git clone https://github.com/thinh1311ss/TicketWave-IE221.git
cd TicketWave-IE221
```

**macOS hoặc Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows PowerShell**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Cài thư viện trong môi trường ảo.

```bash
python -m pip install -r requirements.txt
```

Tạo file `.env` cạnh `manage.py` rồi dán dòng `SECRET_KEY` từ phiếu cá nhân. Nếu không có phiếu, lệnh dưới đây tạo một khóa ngẫu nhiên và dừng nếu file đã tồn tại.

```bash
python -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(64), file=open('.env', 'x'))"
```

```bash
git check-ignore .env
python manage.py check
python config/integration.py
```

Lệnh đầu phải in ra `.env`. Lệnh cuối liệt kê các đường dẫn còn thiếu trong số 39 file. Trước khi đủ các module nghiệp vụ, `python manage.py runserver` chỉ phục vụ trang trạng thái tại [localhost](http://127.0.0.1:8000/). Khởi động lại server sau khi ghép code.

## Ghép ba phần

1. Mỗi thành viên tạo nhánh riêng từ `main`, lần lượt thêm file theo phiếu và push lên đúng nhánh.
2. Mở pull request về `main` sau khi đã gửi đủ phần mình phụ trách. Thịnh xem phần Tường, Tường xem phần Tâm và Tâm xem phần Thịnh. Kiểm tra không có `.env`, phiếu cá nhân, ZIP, dữ liệu SQLite hay mật khẩu.
3. Trước khi merge, người phụ trách thử ghép ba nhánh trên máy theo hướng dẫn bên dưới. Dùng **Create a merge commit** cho các pull request đã đạt để giữ từng commit.
4. Sau khi ghép xong, cả nhóm chuyển về `main`, chạy `git pull --ff-only origin main` và kiểm tra lại.

### Kiểm tra trước khi merge

Chạy từ bản clone sạch đã cấu hình `.env`, sau khi cả ba nhánh đã được push. Nhánh `check/integration` dùng để kiểm tra trên máy. Nếu đã tạo nhánh này, chuyển sang nhánh đó và cập nhật các nhánh cần kiểm tra.

```bash
git fetch origin
git switch -c check/integration origin/main
git merge --no-edit origin/integrate/users-events
git merge --no-edit origin/integrate/orders-coupons
git merge --no-edit origin/integrate/payment-tickets
python config/integration.py
```

Khi có đủ file, chạy lần lượt các lệnh sau. Dùng SQLite mới do Django tạo trên máy này. Giữ riêng CSDL và migration của repo cũ.

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py seed_data
python manage.py test
python manage.py runserver
```

Mốc kiểm tra hiện có là 71 test. Lệnh seed lần đầu tạo 14 tài khoản demo và in mật khẩu cục bộ. Giữ thông tin đăng nhập ở nơi riêng. Swagger nằm tại [API Docs](http://127.0.0.1:8000/api/docs/).

### Kịch bản demo

Trên cùng một máy chủ, Thịnh chọn sự kiện **Giai điệu tháng năm**. Tường dùng Customer đặt 2 vé Phổ thông và 1 VIP với mã `TEST10`. Tâm dùng cùng Customer để thanh toán 405.000 VNĐ trong 10 phút, sau đó dùng Organizer phụ trách sự kiện để quét một mã hai lần. Đối chiếu số vé bán tăng 3, số lượt soát tăng 1 và doanh thu thuần tăng 405.000 VNĐ.
