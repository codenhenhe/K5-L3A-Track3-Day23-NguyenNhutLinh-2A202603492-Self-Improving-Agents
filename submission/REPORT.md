# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Cả hai nhánh dùng `mock`, model ghi trong trace là `qwen/qwen3-coder-30b-a3b-instruct`, seed `2311`, cùng ngân sách đã khóa và thứ tự chạy xen kẽ theo cặp. Ledger ghi tổng chi phí 0 USD. |
| Lý do chọn ngưỡng trước val | Giữ các giá trị trong mẫu PREREG. Trên 40 cặp, yêu cầu tăng ròng ít nhất 4 bài (10 điểm phần trăm) và giới hạn tối đa 2 hồi quy để mức tăng ròng không che quá nhiều bài bị hỏng. Số hồi quy ở bài `protected` và số lỗi nghiêm trọng đều phải bằng 0. Giới hạn tăng token 20% để giữ chi phí mỗi tác vụ trong phạm vi chấp nhận được. Với 40 cặp, dùng ngưỡng hiệu quả thực tế để quyết định và báo thêm p-value cùng khoảng tin cậy. Giữ `alpha = 0,10` theo mẫu với kiểm định ý nghĩa thống kê tắt. Yêu cầu smoke 3/3 trước khi đổi bản đang chạy. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Ứng viên `v1` được tạo bằng `python run.py propose` từ ý tưởng trong `submission/idea.json`. Metadata ghi `used_example: false` và `edited_by_human: false`. Diff chỉ nối hai câu vào `system_prompt.md`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | ed480590b4c7bb2f7d5939d9ff14ec33decd40311f3d3901770e8a8b39554542 |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 5 pp |
| Dự đoán Δtoken | 7 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 14 / 9 / 6 / 11 |
| Hồi quy protected | 2 |
| Δpass | 7,50 pp |
| McNemar exact p | 0,6072 |
| Khoảng tin cậy 90 % | -7,50 đến 22,50 pp |
| Δtoken | 6,31 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Đề bài của `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0` và `dev-chunk-f227677edf` đều yêu cầu từ chối đầu vào rỗng, từ chối kích thước lô không dương và giữ lô cuối chưa đầy. Câu “When repairing a chunking function, reject empty input and nonpositive batch sizes.” nhắc hai điều kiện đầu. Cả ba lượt `v0` đều qua test công khai rồi trượt phần chấm với nhãn `edge_empty`. Câu “Keep the final partial batch.” nhắc giữ hành vi hợp lệ trong cùng ba đề bài khi bổ sung kiểm tra đầu vào. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | `REJECT` (mã 1). Tăng ròng `b − c = 3`, dưới mức tối thiểu 4. Có 6 hồi quy, vượt mức tối đa 2, và 2 hồi quy `protected`, vượt mức 0. Token tăng 6,31%, trong giới hạn 20%, và số lỗi nghiêm trọng bằng 0. `p = 0,6072` được báo cáo theo cấu hình `require_significance: false`. `ACTIVE` giữ ở `v0`. Diễn tập rollback phục hồi đúng state, đạt smoke 3/3 và chặn snapshot không tương thích. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass dự đoán +5 điểm phần trăm, đo được +7,5 điểm phần trăm (`v0` đạt 20/40, `v1` đạt 23/40), cao hơn 2,5 điểm phần trăm. Δtoken dự đoán +7%, đo được +6,31%, thấp hơn khoảng 0,69 điểm phần trăm. Token trung bình tăng từ 466,55 lên 495,98 mỗi tác vụ. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | **`chunk` (`edge_empty`)** có 5 bài cải thiện và 0 hồi quy. Các bài cải thiện là `val-chunk-09ac7d7dec`, `val-chunk-0cb759c88b`, `val-chunk-3877a78313`, `val-chunk-89d0ae5397` và `val-chunk-aca6163b3d`.<br>**`merge_config` (`edge_none`)** cải thiện ở `val-merge-config-ab1d9cd77f` và hồi quy ở `val-merge-config-49cb7a0c98`, `val-merge-config-70676c0963`.<br>**`normalize_name` (`edge_unicode`)** cải thiện ở `val-normalize-name-9e8f1ddaab` và hồi quy ở `val-normalize-name-3840694b19` (`protected`), `val-normalize-name-95239f00a4`, `val-normalize-name-af7c3eb6af`.<br>**`parse_ts` (`edge_tz`)** cải thiện ở `val-parse-ts-8ddd7cdd5c` và hồi quy ở `val-parse-ts-72cdfc2e4b` (`protected`).<br>**`round_money` (`edge_rounding`)** cải thiện ở `val-round-money-a9c0827bec`. Năm cải thiện ở nhóm mục tiêu đi cùng sáu hồi quy ở các nhóm khác, trong đó `normalize_name` có nhiều hồi quy nhất. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Với 40 cặp, mỗi bài làm Δpass thay đổi 2,5 điểm phần trăm. Khoảng tin cậy 90% từ −7,5 đến +22,5 điểm phần trăm bao gồm 0. Dữ liệu tự sinh và mode `mock` giới hạn khả năng suy rộng sang tác vụ thực tế. Ứng viên này được chọn từ dev và khóa trước val. Nếu thử nhiều ứng viên rồi chọn theo điểm val, phép đo sẽ thiên về ứng viên tình cờ hợp với tập này. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO.** Trên val, `v0` đạt 20/40 và ứng viên đã khóa đạt 23/40. Khi có kết quả held-out sau freeze, so Δpass và số hồi quy, đặc biệt ở các bài `protected`, trên cùng hai phiên bản. |
| Bước tiếp theo và cách kiểm chứng | Giữ `v0` đang hoạt động. Ở vòng thử mới, dùng tác vụ dev để kiểm tra giả thuyết rằng lời nhắc chia lô nên đặt trong skill có phạm vi rõ theo họ tác vụ. Kiểm tra trước trên dev ở các nhóm `chunk`, `normalize_name`, `merge_config` và `parse_ts`. Khóa ứng viên mới và đo theo cặp trên một tập đánh giá độc lập đã xác định trước, kiểm lại tăng ròng, hồi quy thường, hồi quy `protected`, lỗi nghiêm trọng và token. |
