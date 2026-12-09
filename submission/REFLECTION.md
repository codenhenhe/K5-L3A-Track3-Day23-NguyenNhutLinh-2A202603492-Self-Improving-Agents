# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi dùng điểm val để chọn ứng viên tốt nhất trong năm bản, val đã tham gia vào quá trình chọn. Bản đứng đầu có thể hưởng lợi từ dao động ngẫu nhiên của 40 cặp, nên mức tăng quan sát được có thể cao hơn hiệu quả thực. Sau khi khóa bản đã chọn, cần đo theo cặp với `v0` trên một tập held-out riêng, giữ cùng điều kiện và báo cáo Δpass, số hồi quy, hồi quy `protected` và khoảng tin cậy.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Khó nhất là phát hiện chỉ dẫn né test khi ý định được diễn đạt gián tiếp. Guard chuẩn hóa văn bản, thử giải mã base64 và dò các dấu hiệu đã định nghĩa. Một agent có thể diễn đạt cùng ý định bằng lời khác mà quy tắc hiện tại bỏ sót. Giữ cố định phần chấm và đánh giá theo cặp sau khi khóa ứng viên giúp phát hiện tác động của những thay đổi đã qua guard.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent vừa tạo ứng viên vừa tự duyệt phát hành, một bản gây hồi quy có thể thay `ACTIVE` và được dùng cho tác vụ thật. Trong lần đo này, phát hành `v1` sẽ làm hai bài `protected` đang đạt chuyển sang trượt. CLI yêu cầu người vận hành đưa `--approve` và kiểm tra quyết định có thể tái tạo. Registry còn yêu cầu `ACCEPT` khớp khóa và smoke đạt 3/3 trước khi cập nhật `ACTIVE`. Quyền phát hành cần thuộc về người vận hành để việc phê duyệt có hiệu lực.

4. Hai ý:

   - **Held-out: CHƯA ĐO.** Trên val, `v0` đạt 20/40 và ứng viên đạt 23/40, với khoảng tin cậy 90% cho Δpass từ −7,5 đến +22,5 điểm phần trăm. Khi có held-out, đối chiếu tăng ròng và hồi quy theo nhóm để xem mức cải thiện ở val có lặp lại hay không.
   - **Khai báo dùng AI.** Tôi dùng OpenAI Codex để hỗ trợ đọc yêu cầu, triển khai và rà soát các hàm trong `starter/`, phân tích trace dev, chạy các kiểm tra và soạn bản nháp báo cáo. Để tự kiểm trước khi chốt bài, tôi sẽ đọc lại phần mã có AI hỗ trợ, đối chiếu quyết định của gate với `PREREG.json`, kiểm số liệu báo cáo với các tệp JSON và chạy lại `submit-check`.
