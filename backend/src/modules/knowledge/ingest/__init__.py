"""Nạp tài liệu PDF thành chunk có vector (thuần xử lý, không chạm DB).

PDF --Docling--> DoclingDocument --HybridChunker--> đoạn (giữ trang nguồn) --làm sạch tiếng Việt-->
gán kho / safety_tier theo dải trang admin nhập (như script Docling cũ) --> BGE-M3 (1024 chiều).
Ghi DB do knowledge.service đảm nhận.
"""
