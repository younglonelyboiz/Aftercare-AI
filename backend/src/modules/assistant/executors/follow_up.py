"""Tái khám theo giờ và ngày địa phương, không giả định lịch đã qua là sắp tới."""
from datetime import datetime

from src.modules.assistant.executors.medication import local_now
from src.modules.assistant.tools.get_active_plan import GetActivePlanArgs, _vn_date
from src.modules.assistant.schemas import ToolResult


class GetEpisodeInfoTool:
    """Tool riêng cho executor; public service kiểm quyền trước khi trả dữ liệu."""
    name = 'get_episode_info'
    description = 'Đọc thông tin đợt và lịch tái khám có kiểm quyền.'
    args_schema = GetActivePlanArgs

    def run(self, args, ctx):
        from src.modules.care import service
        return ToolResult(self.name, ok=True, data=service.get_episode(ctx, args.ma_dot))


def compute_follow_up(episode: dict, now: datetime) -> dict:
    """Số ngày còn lại là chênh lệch ngày lịch, không làm tròn khoảng giờ."""
    current = local_now(now)
    at = episode.get('tai_kham_luc')
    if at is None:
        return {'trang_thai': 'chua_co_lich'}
    at = local_now(datetime.fromisoformat(at) if isinstance(at, str) else at)
    passed = at < current
    return {'trang_thai': 'da_qua' if passed else 'sap_toi',
            'tai_kham_luc': at.isoformat(), 'ngay': at.date().isoformat(), 'gio': at.strftime('%H:%M'),
            'noi_tai_kham': episode.get('noi_tai_kham'),
            'ghi_chu_tai_kham': episode.get('ghi_chu_tai_kham'),
            'so_ngay_con_lai': None if passed else (at.date() - current.date()).days}


def render_follow_up(data: dict) -> str:
    """Không bổ sung ngày, giờ hoặc địa điểm nếu nguồn không có."""
    if data['trang_thai'] == 'chua_co_lich':
        return 'Chưa có lịch tái khám.'
    prefix = 'Lịch tái khám đã qua' if data['trang_thai'] == 'da_qua' else 'Lịch tái khám sắp tới'
    text = f"{prefix}: ngày {_vn_date(data['ngay'])} lúc {data['gio']}."
    if data.get('noi_tai_kham'):
        text += f" Nơi tái khám: {data['noi_tai_kham']}."
    if data['so_ngay_con_lai'] is not None:
        text += f" Còn {data['so_ngay_con_lai']} ngày theo lịch."
    if data.get('ghi_chu_tai_kham'):
        text += f" Ghi chú: {data['ghi_chu_tai_kham']}"
    return text
