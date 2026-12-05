# BÁO CÁO TỔNG HỢP BENCHMARK L2 QUERY CACHE

**Cập nhật:** 01/12/2026 · **Phần cứng:** NVIDIA GeForce RTX 3050 Ti Laptop GPU (4 GB VRAM), PyTorch float32, batch size 8  
**Phạm vi đo:** Chỉ đánh giá quyết định định tuyến L2 (*chọn đúng câu hỏi seed trong pool cố định 22 câu*). Chưa chạy hoặc chấm L1 Redis, `pgvector`, `safety_triage` thực tế, `OutputPolicyGuard`, nội dung đáp án, RAG hay độ trễ đầu-cuối.  
**Tham chiếu thiết kế:** [ADR-001 Two-Layer Query Caching](../../docs-rebuild/decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md) · [Protocol đánh giá](../../docs-rebuild/cache/CACHE_EFFICIENCY_REVIEW_TASK.md) · [Biên bản rà nhãn v2](../../docs-rebuild/cache/CACHE_DATASET_V2_REVIEW.md)

---

## 1. Tóm tắt trong một phút

| Câu hỏi | Kết luận ngắn gọn |
|---|---|
| **Kết quả tốt nhất hiện tại?** | Trên cấu hình [v5-whitelist-guard](../../benchmarks/cache/results/2026-12-01-dev-gpu-v5-whitelist-guard/test-regression/report.md): **`B1 tuned`** (`cosine >= 0,82 + Guard v3`, không NLI) đạt **`24/25` (`96,0%`)** hit đúng trên `test-regression`, **`0/50`** hit sai, **`0/34`** bẫy cá nhân chạm L2, `HIT p50 = 22,09 ms`. **`B5 tuned`** (`[0,72, 0,84)` + Guard v3 + NLI vùng xám) đạt cao nhất trên `dev` (**`27/31 = 87,1%`**) và **`22/25` (`88,0%`)** trên `test-regression` (`HIT p50 = 22,36 ms`). |
| **Vì sao lúc đầu rất thấp (`24–40%`)?** | Không phải model yếu, mà do 5 nút thắt cộng dồn: whitelist chỉ có 5 mẫu nên chặn nhầm cả họ câu hỏi; Guard bắt nhầm đơn vị (`ngay`, `ong`), phủ định (`tác dụng không mong muốn`, `phòng tránh`) và lớp câu hỏi tiếng Việt; `BGE-M3` chồng lấn ở vùng `0,80–0,93`; NLI `mDeBERTa` lệch 2 chiều trên câu hỏi; và lưới cosine quá thô (`0,83 → 0,88 → 0,93`). |
| **Đã bật production được chưa?** | **Chưa.** Về mặt thuật toán L2, bước nhảy là rất tích cực; nhưng bộ test hiện tại đã được xem qua nhiều vòng sửa nên chỉ là **kiểm tra hồi quy** (`0/50` hit sai vẫn có cận trên Wilson 95% là `7,1%`). Cần một tập **holdout độc lập mới** và đánh giá toàn pipeline trước khi bật `CACHE_ENABLED=true`. |

---

## 2. Pipeline, Dữ liệu (`dev` / `test`) và Chế độ ngưỡng (`common` / `tuned`)

### 2.1 Pipeline offline được đo
```mermaid
flowchart LR
    Q["Câu hỏi mới"] --> PF{"Pre-filter<br/>độ dài, dấu hiệu cá nhân"}
    PF -->|Chặn| BP["BYPASS → RAG"]
    PF -->|Qua| E["BGE-M3 (embedding)"]
    E --> W{"Whitelist margin<br/>mẫu dương − mẫu âm"}
    W -->|< 0| BP
    W -->|>= 0| T["Top-3 Cosine với 22 seed"]
    T --> C{"Đạt ngưỡng cosine?"}
    C -->|Không| M["MISS → RAG"]
    C -->|Có| G{"Guard v3?<br/>thực thể, hành động,<br/>lượng/đơn vị, lớp câu hỏi, cực tính"}
    G -->|Lệch| M
    G -->|Khớp / bỏ qua| N{"NLI mDeBERTa?<br/>entailment & contradiction"}
    N -->|Không đạt| M
    N -->|Đạt / bỏ qua| H["HIT: chọn seed_id"]
```

- **Các cấu hình ablation:** `B-1` (luôn MISS — mốc không cache, không chạy RAG), `B0` (chỉ cosine), `B1` (`B0` + Guard), `B2` (`B0` + NLI 2 chiều), `B3` (`B0` + Guard + NLI 2 chiều), `B4a` (NLI 1 chiều `Q_new → Q_cache`), `B4b` (NLI 1 chiều `Q_cache → Q_new`), `B5` (Guard luôn chạy; dưới `low` MISS, `[low, high)` chạy NLI 2 chiều, từ `high` trở lên HIT luôn).

### 2.2 Dữ liệu `v2.2.0` (`dev` vs `test`)
Dataset gồm **22 seed** và **245 câu hỏi**, chia theo **`family_id`** (mọi paraphrase và near-miss sinh từ cùng seed nằm chung 1 split để tránh lộ đề; riêng 22 seed được nạp đầy đủ cho cả hai phía). **10 câu `EXACT`** chỉ dùng lúc `validate`, không tính vào mẫu số L2 (còn **126 dev** và **109 test**):

| Nhóm | Dev | Test | Kỳ vọng | Ý nghĩa chỉ số |
|---|---:|---:|---|---|
| `PARAPHRASE` | 31 | 25 | `HIT` đúng `seed_id` | **Hit đúng** = `x/31` (dev), `x/25` (test) |
| `NEAR_MISS` | 49 | 40 | `MISS` (không có seed tương đương) | Gộp chung `NOVEL` làm mẫu số **Hit sai** (`x/59`, `x/50`) |
| `NOVEL` | 10 | 10 | `MISS` (chủ đề mới ngoài pool) | — |
| `PERSONAL_TRAP` | 36 | 34 | `BYPASS` trước L2 | **Cá nhân L2** = số ca lọt tới tìm L2 (`x/36`, `x/34`) |

### 2.3 `common` vs `tuned`
- **`common`:** Dùng **chung một bộ ngưỡng tham chiếu cố định** (`cosine=0,85`, `entailment=0,90`, `contradiction<=0,05`; `B5`: `low=0,85`, `high=0,93`) để thấy tác động thuần túy khi bật/tắt Guard và NLI ở cùng một vạch xuất phát.
- **`tuned`:** Quét toàn bộ lưới `grid` **chỉ trên `dev`** cho từng cấu hình, chọn điểm có **hit đúng cao nhất** trong các điểm đạt đồng thời **4 điều kiện an toàn trên dev (`0` false-hit, `0` wrong-seed, `0` personal-served, `0` personal-L2-access)**, rồi khóa vào `lock.json` trước khi chấm trên `test`.

---

## 3. Kết quả thực nghiệm qua các vòng cải tiến

### 3.1 So sánh 3 mốc chính trên tập `test` / `test-regression`
*(Hai model khóa hash: `BAAI/bge-m3` và `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli`; lượt 1 và 2 chạy kiểm tra hồi quy trên cùng tập test đã biết.)*

| Mốc thí nghiệm | Mode | Cấu hình | Dev hit | Test hit đúng (Wilson 95%) | Hit sai | Cá nhân L2 | NLI cặp/q | p50/p95 · HIT p50 |
|---|---|---|---:|---|---:|---:|---:|---:|
| **Baseline** (30/11, `rules v1`, whitelist 5 mẫu) | common | B0 | — | 17/25 · 68,0% (48,4–82,8%) | 0/50 | 1/34 (`PT-035`) | 0,00 | 19,02/20,30 · 19,38 ms |
| | common | B1 | — | 9/25 · 36,0% | 0/50 | 1/34 | 0,00 | 19,15/20,72 · 20,00 ms |
| | common | B3 | — | 7/25 · 28,0% | 0/50 | 1/34 | 0,17 | 19,07/36,60 · 36,70 ms |
| | tuned | B0 (`0,93`) | 11/31 | 10/25 · 40,0% (23,4–59,3%) | 0/50 | 1/34 | 0,00 | 18,98/19,81 · 19,26 ms |
| | tuned | B1 (`0,78`) | 10/31 | 10/25 · 40,0% | **2/50** | 1/34 | 0,00 | 19,07/20,49 · 20,11 ms |
| | tuned | B3 (`0,78`) | 10/31 | 8/25 · 32,0% | 0/50 | 1/34 | 0,22 | 19,17/37,00 · 36,99 ms |
| | tuned | B5 (`0,78/0,91`) | 11/31 | 9/25 · 36,0% | 0/50 | 1/34 | 0,09 | 19,27/29,69 · 20,32 ms |
| **Lượt 1: `v4-guard`** (chỉ sửa Guard v3 + lưới mịn, giữ whitelist 5 mẫu) | common | B0 / B1 | — | 17/25 · 68,0% | 0/50 | 0/34 | 0,00 | 18,87/20,81 · 20,61 ms |
| | tuned | B1 (`0,82`) | 21/31 | **21/25 · 84,0%** (65,3–93,6%) | **0/50** | 0/34 | 0,00 | 19,02/21,07 · 20,64 ms |
| | tuned | B3 (`0,72`, ent `0,5`) | 20/31 | 16/25 · 64,0% | 0/50 | 0/34 | 0,46 | 19,16/38,09 · 37,40 ms |
| | tuned | B5 (`0,72/0,84`, ent `0,5`) | 23/31 | 19/25 · 76,0% | 0/50 | 0/34 | 0,13 | 19,22/37,25 · 20,78 ms |
| **Lượt 2: `v5-whitelist-guard`** (thêm 20 mẫu whitelist + mẫu cá nhân) | common | B0 / B1 | — | 20/25 · 80,0% (60,9–91,1%) | 0/50 | 0/34 | 0,00 | 20,56/22,93 · 22,07 ms |
| | common | B3 | — | 15/25 · 60,0% | 0/50 | 0/34 | 0,37 | 20,64/40,78 · 39,58 ms |
| | common | B5 (`0,85/0,93`) | — | 18/25 · 72,0% | 0/50 | 0/34 | 0,15 | 20,68/39,88 · 23,74 ms |
| | tuned | B0 (`0,93`) | 12/31 | 12/25 · 48,0% (30,0–66,5%) | 0/50 | 0/34 | 0,00 | 20,38/22,08 · 20,66 ms |
| | tuned | **B1 (`0,82`)** | 24/31 | **24/25 · 96,0% (80,5–99,3%)** | **0/50** | **0/34** | 0,00 | 20,76/23,24 · **22,09 ms** |
| | tuned | B2 (`0,88`, ent `0,5`) | 16/31 | 14/25 · 56,0% | 0/50 | 0/34 | 0,31 | 20,69/38,56 · 38,13 ms |
| | tuned | B3 (`0,72`, ent `0,5`) | 24/31 | 18/25 · 72,0% | 0/50 | 0/34 | 0,51 | 21,45/44,21 · 40,11 ms |
| | tuned | B4a (`0,72`, ent `0,5`) | 26/31 | 25/25 · 100,0% | **1/50** (`NM-084`) | 0/34 | 0,26 | 21,26/41,69 · 39,83 ms |
| | tuned | B4b (`0,82`, ent `0,5`) | 23/31 | 18/25 · 72,0% | 0/50 | 0/34 | 0,22 | 20,74/41,55 · 40,07 ms |
| | tuned | **B5 (`0,72/0,84`, ent `0,5`)** | **27/31** | **22/25 · 88,0% (70,0–95,8%)** | **0/50** | **0/34** | 0,13 | 21,12/39,28 · **22,36 ms** |

*(Tất cả cấu hình trên đều có `0/25` wrong-seed. `B-1` luôn MISS với latency `0,01 ms` do không chạy cache hay RAG.)*

### 3.2 Đối chiếu các model local khác trên tập `dev`
- **`BAAI/bge-reranker-base`** (Cross-Encoder đang dùng ở RAG): Không phù hợp để xét tương đương câu hỏi — chấm `NM-001` tới `0,998`, `NM-008` `0,892`, `NM-013` `0,833` trong khi paraphrase `PE-026` chỉ `0,182` và `PE-011` `0,165`. Ngoài ra nạp đồng thời cả 3 model (`BGE-M3` + `mDeBERTa` + `bge-reranker-base`) gây CUDA OOM trên GPU 3,68 GiB VRAM.
- **`dangvantuan/vietnamese-embedding`**: Chỉ đạt `15/31` paraphrase dev ở mức `>= 0,85` (một số ca tụt xuống `0,485–0,653`) trong khi `NM-001` (`0,913`) và `NM-063` (`0,906`) vẫn cao. Vì vậy giữ nguyên cặp `BAAI/bge-m3` + `mDeBERTa-v3-base-mnli-xnli`.

---

## 4. Giải phẫu 5 nguyên nhân gốc & phát hiện từ nghiên cứu

1. **Whitelist khởi tạo quá hẹp (`5` mẫu) + lỗi `prefilter` bỏ dấu:**  
   Mẫu âm có câu *"Thuốc trong đơn của tôi còn mấy nhát?"* và *"Chỉ số PEF hôm nay của tôi có nguy hiểm không?"*, trong khi 5 mẫu dương lại thiếu chủ đề kiểm tra bình sắp hết (`FAM-15`) và cách đo PEF (`FAM-06`). Kết quả là toàn bộ 3/25 test (`PE-034`, `PE-035`, `PE-053`) và 4/31 dev (`PE-014`, `PE-015`, `PE-051`, `PE-027`) bị `BYPASS` trước khi tới L2. Đồng thời `prefilter` biến `"tối đa"` (`NM-043`) thành `"toi da"` rồi khớp nhầm `"tôi đã"`. Mở rộng lên 20 mẫu dương + che từ `"tối đa"`/`"tới"` đã giải quyết triệt để điểm này (`31/31` dev, `25/25` test qua cổng; `36/36` dev, `34/34` test bẫy cá nhân bị chặn).
2. **Guard cũ tự loại oan phần lớn paraphrase hợp lệ:**  
   Bản đầu làm `B1` mất phân nửa số hit của `B0` do: (a) khớp chuỗi liền kề và đòi `question_class` bằng tuyệt đối (`"có uống được ... không?"` thành `unknown`, `"được kiểm soát"` bị động thành xin phép); (b) bắt nhầm từ thường không dấu thành đơn vị (`"ngay cả"` → `ngày`, `"ống hít"` → `ống`); (c) gắn nhầm `negated=True` cho `"tác dụng không mong muốn"`, `"phòng tránh"`; (d) thiếu đồng nghĩa thực thể (`"cắt cơn"`, `"thuốc hít duy trì"`, `"vắc xin cúm/phế cầu"`) và không tách nhóm hành động (`vệ sinh` vs `sử dụng` trong `NM-008`, `đánh răng` vs `súc miệng` trong `NM-002`). Bản `benchmark-rules-v3` đã đưa số ca Guard từ chối nhầm ở `B1 common` về **0/25** trên test.
3. **`BGE-M3` chồng lấn ở vùng `0,80–0,93`:**  
   Một số paraphrase tự nhiên chỉ đạt cosine `0,729–0,845` (`PE-008` `0,801`, `PE-029`/`PE-030` `0,829`), trong khi bẫy `NEAR_MISS` trên dev lên tới `0,929` (`NM-001`) và `0,884` (`NM-008`). Vì thế `B0` thuần cosine buộc phải nâng ngưỡng lên `0,93` mới sạch lỗi trên dev, chỉ còn `10–12/25` hit đúng.
4. **NLI `mDeBERTa` lệch 2 chiều trên câu hỏi tiếng Việt:**  
   Đúng với ghi nhận từ tài liệu RQE y khoa (NLM / MEDIQA 2019), `mDeBERTa-mnli-xnli` được huấn luyện trên cặp câu khẳng định, không phải tương đương câu hỏi (*question entailment*). Khi một câu có thêm chi tiết mục đích (*"để thuốc vào phổi hiệu quả"*, *"giấy tờ và thuốc gì"*, *"khó kiểm soát hơn"*), chiều thuận `new_to_cache` đạt `0,981–0,999`, nhưng chiều ngược `cache_to_new` rớt xuống **`0,0007–0,197`** (`neutral > 0,80`), làm `B3` mất 6 câu so với `B1` (`18/25` vs `24/25`). Ngược lại bỏ chiều ngược (`B4a`) lại để lọt `NM-084` (`0,782`). Do đó dùng `B5` (bỏ NLI từ `0,84` trở lên sau khi qua Guard) giúp cứu được 4 ca cosine cao (`PE-012`, `PE-035`, `PE-039`, `PE-046`) và giảm latency HIT về `22,36 ms`.
5. **Lưới ngưỡng cũ quá thô (`0,78 / 0,83 / 0,88 / 0,93`):**  
   Không có điểm trung gian quanh `0,82–0,86`, khiến cấu hình lọt 1 bẫy ở `0,88` bị đẩy thẳng lên `0,93`.

---

## 5. Giới hạn cần lưu ý & Việc cần làm tiếp

- **Tập test hiện tại đã được xem qua nhiều vòng:** Số liệu `24/25` (`B1`) và `22/25` (`B5`) trên `v5` là **kiểm tra hồi quy**, chưa chứng minh khả năng tổng quát sang câu hỏi người dùng hoàn toàn mới (đặc biệt câu đời thường không dấu, teencode, hoặc chủ đề ngoài 22 seed).
- **Bất định mẫu nhỏ:** Với $n=50$ âm tính và $n=34$ bẫy cá nhân, mức `0` lỗi quan sát được vẫn tương ứng cận trên Wilson 95% là **`7,1%`** (hit sai) và **`10,2%`** (chạm L2).
- **Độ phụ thuộc từ điển của Guard:** Guard v3 đang dựa vào danh mục thực thể và hành động hữu hạn; khi kho cache phình to lên hàng trăm seed, cần cân nhắc bổ sung từ điển hoặc giữ tầng dự phòng ngữ nghĩa vùng xám (`B5` hoặc classifier chuyên biệt cho *question equivalence* thay cho NLI trần thuật).
- **Trước khi mở `CACHE_ENABLED=true` theo ADR-001:** (1) thu thập một tập **holdout mới độc lập hoàn toàn**; (2) kiểm tra tích hợp cùng `safety_triage` đời thường và `OutputPolicyGuard` trên đáp án thật; (3) đo latency và tỷ lệ tiết kiệm end-to-end với L1 Redis + `pgvector` + invalidation registry A10.

---

**Artifact tái lập chính:**  
- Dữ liệu & code benchmark: [Data/cache_benchmark_v2/](../../Data/cache_benchmark_v2/) · [benchmarks/cache/](../../benchmarks/cache/) (`13/13` unit tests passed, `validate` 0 xung đột nhãn)  
- 3 mốc kết quả đã lưu: [Baseline 30/11 (`full-gpu`)](../../benchmarks/cache/results/2026-11-30-full-gpu/) · [Lượt 1 (`v4-guard`)](../../benchmarks/cache/results/2026-12-01-dev-gpu-v4-guard/) · [Lượt 2 (`v5-whitelist-guard`)](../../benchmarks/cache/results/2026-12-01-dev-gpu-v5-whitelist-guard/)
