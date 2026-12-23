# NICHE - Hướng dẫn khởi động Windows

## 1. Cài lần đầu

Giải nén ZIP source code cuối cùng. Đặt 4 file .bat, hướng dẫn này và thư mục scripts/ vào **thư mục gốc chứa app.py và requirements.txt** (không tạo thêm tầng thư mục).

Python 3.13 được khuyến nghị cho bản Windows đã kiểm thử. Nếu chưa có Python, cài từ python.org theo hướng dẫn của nhóm. Máy cần mạng hoặc kho wheel được phép để cài dependencies.

Dataset không đi kèm bộ khởi động và không nằm trong ZIP nộp. Lấy từ nguồn BTC/team được phép, giữ nguyên cấu trúc:

- data/ai-merchant-revenue-assurance/data/revenue_assurance.sqlite
- data/ai-merchant-revenue-assurance/practice_set/practice_t2_payouts.csv

Giữ nguyên cả thư mục dataset được cấp để các chức năng khác sử dụng. Không tải dữ liệu lên hosting/GitHub hoặc chia sẻ nếu chưa được phép. Dev1 và Dev2 đã đối chiếu SHA256 bộ hai file tại checkpoint ngày 22/12; nếu dùng cho Joint UAT cần đối chiếu lại:

- SQLite: 36A41C4C3D23FFAFEFD082572AA22FBB71A5F673D30ECC9003DD94AEA6FCE34D
- CSV: 188CCBB54F561FBE955067B751DB3864B840B8EE8638220726643B8E6D5E791A

Bấm đúp **SETUP.bat**; đợi thông báo SETUP COMPLETE. Cài thư viện và khởi tạo session demo, governance, consent/RM. Không chạy regression khi sử dụng demo. Setup không xóa session hiện có hoặc database ứng dụng.

## 2. Mỗi lần sử dụng

Bấm đúp **START_NICHE.bat**, giữ cửa sổ đang chạy mở. Sau khi hai health check thành công, trình duyệt mở http://127.0.0.1:8502. Backend chạy http://127.0.0.1:8000. Cả hai chỉ listen localhost. Nếu port đang bận, dừng server cũ đúng cách; launcher không tự giết process khác.

Mock Preview là chế độ ban đầu. Để chạy Live API:
1. Bấm đúp **DEMO_LOGIN.bat**; chọn đúng demo role. Token local được copy vào clipboard, không in ra terminal.
2. Trong NICHE Integration Controls: chọn Live API, dán vào Backend Bearer token, bấm Connect / refresh session. Xóa clipboard sau khi dán. Không gửi token, chụp token hoặc lưu screenshot có secret.
3. Chờ tải snapshot (lần đầu có thể lâu do tính KPI). Role/scope do Backend xác định.
4. Đổi tài khoản bằng cách chọn lại local demo role và kết nối lại. Không dùng chung token giữa máy.

Model ngoài mặc định tắt; dùng deterministic fallback. Không có thực thi tài chính tự động. Demo account là danh tính giả lập, không phải cơ chế xác thực production.

## 3. Dừng

Bấm đúp **STOP_NICHE.bat** và chờ thông báo Launcher finished trong cửa sổ START. Hoặc Ctrl+C tại cửa sổ START. STOP chỉ yêu cầu dừng các server được chính launcher tạo, không tác động server khởi động thủ công.
Nếu launcher bị đóng bất ngờ, kiểm tra và dừng các process còn chạy trước khi xóa marker .env.niche_launcher/run.json. Không xóa database để xử lý lỗi.

## 4. Bàn giao

Giữ bộ khởi động trong root source code. Không đóng gói .venv, data/, .env*, .env.niche_sessions.json, database/app_state.sqlite, app DB backup, log, cache hoặc secret. Tất cả chỉ tạo local.
Nếu session hết hạn, liên hệ Dev1 để rotate bộ demo có kiểm soát; không xóa/ghi đè tùy tiện.
Bộ khởi động không thay đổi API Contract, Backend, Rule Engine hoặc source frontend. Chưa phải production deployment; cần xác minh lần cài mới thực tế trên Windows trước khi gọi là clean-install verified.
