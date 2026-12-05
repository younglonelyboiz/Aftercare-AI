# Đánh giá RAG theo RAGAS (bản 2): chất lượng câu trả lời

Ngày chạy: 05/12/2026 · Script: `backend/tests/eval/run_ragas_eval.py` · Kết quả chi tiết: `backend/tests/eval/results/ragas_gemini-3.7-flash_20261205_212906.json`

Bản này thay cho `reports/archive/RAGAS_BENCHMARK_REPORT.md`. Bản cũ bị neo điểm và đo sai định nghĩa (xem mục 5).

## 1. Kết luận

Cấu hình mới:
- Model sinh câu trả lời: `google/gemini-3.7-flash`, temperature 0.
- Thứ tự đoạn đưa cho LLM: kẹp bánh mì.

So với cấu hình cũ (`gpt-4o`, temperature 0,2, thứ tự theo rerank), trên cùng 30 câu:

- **Câu trả lời qua Output Guard tăng gấp đôi:** 9/30 → **19/30**. Trên đủ 50 câu, tỉ lệ qua là **72%**.
- **Bám tài liệu gần như giữ nguyên:** Faithfulness 0,912 → 0,876.
- **Rẻ hơn khoảng 2,7 lần:** khoảng 0,0125 → **0,0046 USD** mỗi câu trả lời.
- **Đổi lại, chậm hơn:** sinh câu trả lời mất p50 khoảng 3,6 s → 5,6 s, do model luôn suy nghĩ trước khi trả lời.

Lượt mới thay đổi cùng lúc 3 yếu tố: model, thứ tự đoạn và temperature. Vì vậy kết quả chỉ cho phép nói cấu hình mới tốt hơn cấu hình cũ, không tách được phần đóng góp của từng yếu tố.

## 2. Thiết lập

| Thành phần | Giá trị |
|---|---|
| Bộ câu hỏi | `Data/golden_dataset_v2.json`, 50 câu. Dev = TC01–20, test = TC21–50 |
| Truy hồi | `knowledge.service.search` của app: router 2 kho → dense `bge-m3` + BM25 → RRF → rerank `bge-reranker-v2-m3`, chỉ lấy đoạn đã duyệt, **top 5** |
| Thứ tự đoạn đưa cho LLM | Kẹp bánh mì `[1, 3, 5, 4, 2]` (`order_evidence` trong app) |
| Prompt sinh | Prompt A14 của app (`answer.md`): trích nguyên văn, có dòng "Tài liệu tham khảo" |
| Model sinh | `google/gemini-3.7-flash`, temperature 0, mức suy nghĩ `minimal`, tối đa 1024 + 3072 token. Không câu nào bị cắt cụt |
| Giám khảo | `openai/gpt-4o`, temperature 0. Khác hãng với model sinh, để tránh giám khảo chấm dễ cho câu do chính nó viết |
| Output Guard | Output Guard của app. Chỉ ghi nhận đạt hoặc không, không ảnh hưởng điểm RAGAS |

## 3. Cách tính 4 chỉ số (đúng định nghĩa RAGAS)

| Chỉ số | Cách tính |
|---|---|
| **Faithfulness** | Giám khảo tách câu trả lời thành các ý, không được xem tài liệu ở bước này. Sau đó kiểm từng ý với các đoạn đã đưa cho LLM. **Điểm = số ý có bằng chứng / tổng số ý.** |
| **Answer Relevancy** | Giám khảo viết 3 câu hỏi ngược từ câu trả lời. **Điểm = trung bình cosine (`bge-m3`) giữa các câu đó và câu hỏi gốc.** Bằng 0 nếu câu trả lời né tránh. Không dùng đáp án chuẩn. |
| **Context Precision** | Giám khảo xét từng đoạn lấy về có giúp đi tới đáp án chuẩn không. **Điểm = average precision theo thứ hạng rerank.** |
| **Context Recall** | Tách đáp án chuẩn thành các ý. **Điểm = số ý tìm thấy trong các đoạn lấy về / tổng số ý.** |

**Chống giám khảo chấm dễ dãi:**
- Mỗi khi chấm "có", giám khảo phải đưa **câu trích nguyên văn** từ 6 đến 40 từ.
- Code tự kiểm tra câu trích có thật trong tài liệu không. Không tìm thấy thì tính là "không".
- Đã kiểm chứng trên TC21: câu trích chỉ gồm từ khoá ("dùng SABA đơn thuần") bị loại.

**Các bước khác:**
- Prompt giám khảo không có điểm mẫu.
- Dữ liệu chèn vào prompt được bọc trong thẻ XML.
- Dòng "Tài liệu tham khảo: CHK-…" được bỏ trước khi chấm, ở mọi vị trí.
- Context Precision và Context Recall luôn tính theo thứ tự rerank, nên giống hệt nhau giữa các lượt có cùng phần truy hồi. Đây cũng là một cách kiểm tra giám khảo chấm ổn định.

## 4. Kết quả

### 4.1 Cấu hình mới, đủ 50 câu

| Chỉ số | Dev (20) | Test (30) | Cả 50 |
|---|---|---|---|
| Faithfulness | 0,869 | 0,928 | **0,905** |
| Answer Relevancy | 0,653 | 0,671 | **0,664** |
| Context Precision | 0,884 | 0,795 | **0,831** |
| Context Recall | 0,761 | 0,797 | **0,783** |
| Có ít nhất 1 đoạn đúng trong top 5 | 100% | 73,3% | 84,0% |
| **Qua Output Guard** | 70% | 73% | **72% (36/50)** |
| LLM có trích đoạn đúng (khi có đoạn đúng trong top 5) | 90% | 95% | 93% |
| Độ trễ sinh câu trả lời p50 | 5,7 s | 5,6 s | 5,6 s (p95 9,6 s, lớn nhất 11,7 s) |
| Chi phí mỗi câu trả lời | — | — | 0,0046 USD (trung bình 442 token suy nghĩ) |

- Cả 14 câu bị Output Guard chặn đều do `OUT-GROUNDING`. Phần lớn là chặn oan: LLM trích đúng nhưng bỏ nhãn đầu câu hoặc ký hiệu markdown. Sau khi nới luật (chỉ nhận trọn vế, không bỏ phần mang phủ định hoặc điều kiện), chấm lại offline cùng 50 câu trả lời: **44/50 (88%)** qua Guard. Xem `TONG_HOP_DANH_GIA.md` mục 9.
- Phần truy hồi ở đây là `search()` của app: lấy dư 15 ứng viên rồi lọc đoạn đã duyệt. Do cách lấy khác nhau, tỉ lệ có đoạn đúng trong top 5 không trùng hẳn với Hit@5 của benchmark IR.

### 4.2 So với cấu hình cũ (cùng 30 câu TC01–TC30)

| | gpt-4o · thứ tự rerank · temperature 0,2 | **gemini-3.7-flash · kẹp bánh mì · temperature 0** |
|---|---|---|
| Faithfulness | 0,912 | 0,876 |
| Answer Relevancy | 0,697 | 0,659 |
| Context Precision | 0,867 | 0,867 |
| Context Recall | 0,757 | 0,756 |
| **Qua Output Guard** | **9/30** | **19/30** |
| Độ trễ sinh p50 | ~3,6 s | 5,6 s |
| Chi phí mỗi câu | ~0,0125 USD | 0,0046 USD |

Context Precision và Context Recall khớp nhau giữa hai lượt. Điều này đúng như mong đợi vì cùng phần truy hồi, và xác nhận giám khảo chấm ổn định.

### 4.3 Lost in the middle

Đếm theo vị trí của đoạn đúng tốt nhất trong danh sách rerank (hạng 3–4 là phần giữa):

| | Đoạn đúng tốt nhất ở hạng 3–4: LLM có dùng |
|---|---|
| gpt-4o, thứ tự rerank (29 câu) | 2/7 |
| gemini-3.7-flash, kẹp bánh mì (50 câu) | 5/5 |

Kết quả khớp với lý do áp dụng kẹp bánh mì. Nhưng mẫu nhỏ và hai lượt khác nhau cả về model, nên chỉ coi là dấu hiệu, không phải kết luận.

## 5. Khác biệt so với bản RAGAS cũ

| | Bản cũ (`archive/RAGAS_BENCHMARK_REPORT.md`) | Bản 2 |
|---|---|---|
| Bộ câu hỏi | golden v1, 20 câu, nhãn chunk của phiên bản cũ | golden v2, 50 câu, chia dev/test |
| Truy hồi | `backend/app` cũ (đã xoá), top 3 | `search()` của app hiện tại, top 5 |
| Model sinh | Gemini 2.5 Flash, khác model của app | Đúng model và prompt của app |
| Faithfulness | Một điểm cảm tính. Prompt có ví dụ `"score": 1.0` → 19/20 câu được 1,0 | Chấm theo từng ý, kèm câu trích được code kiểm tra |
| Answer Relevancy | So với đáp án chuẩn (thực chất là Answer Correctness). Prompt có ví dụ `0.95` → cả 20 câu đều 0,95 | Câu hỏi ngược + cosine, đúng định nghĩa |
| Context Precision/Recall | So mã chunk, không gọi LLM (trùng với Hit@3 và AP@3) | Giám khảo xét nội dung, kèm câu trích |
| Lưu kết quả | Cộng dồn, không có khoá (trộn nhiều lần chạy) | Lưu theo từng bước, khoá bằng hash (model, prompt, temperature, mức suy nghĩ) |

Vì vậy điểm của bản cũ (Faithfulness 0,995, Answer Relevancy 0,95) **không so được** với bản này.

## 6. Hạn chế

- **Đáp án chuẩn có ý không có trong tài liệu,** ví dụ "gọi 115" ở TC01. Context Recall vì vậy không đạt 1 ở những câu này, dù truy hồi đúng.
- **Answer Relevancy là cosine,** nên thang điểm phụ thuộc model embedding. Chỉ dùng để so giữa các cấu hình, không đọc như "đúng 66%".
- **Giám khảo có thể vẫn hơi dễ dãi** với câu trích gần đúng. Nên đối chiếu khoảng 10 câu với điểm người chấm tay.
- **Câu hỏi đưa vào tìm kiếm là nguyên văn câu của người bệnh.** Trong app, planner viết lại câu hỏi trước khi tìm, nên phần truy hồi thật có thể khác một chút.
- **Temperature 0 không đảm bảo kết quả giống hệt nhau mỗi lần** khi gọi model qua API.
- **Lượt so sánh 4.2 thay đổi 3 yếu tố cùng lúc** (model, thứ tự đoạn, temperature). Lượt gpt-4o chỉ có 30 câu vì khoá API hết hạn mức giữa chừng.
- **Cỡ mẫu 50 câu, một người gán nhãn.** Mỗi câu chiếm 2 điểm phần trăm.

## 7. Chạy lại

```
cd backend
../venv/bin/python -m tests.eval.run_ragas_eval --gen-model google/gemini-3.7-flash --reasoning minimal
```

Kết quả đã lưu trong `tests/eval/results/ragas_cache.json` được dùng lại, chỉ phần nào thay đổi mới gọi LLM.

Chi phí lần chạy này: khoảng 1,06 USD giám khảo và 0,23 USD sinh câu trả lời.
