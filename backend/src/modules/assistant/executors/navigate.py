"""Whitelist tab thật tại frontend/src/components/Patient/PatientDashboard.jsx:20."""
from types import MappingProxyType

NAVIGATE_TABS = MappingProxyType({
    'navigate:plan': 'plan',
    'navigate:history': 'history',
    'navigate:checkin': 'checkin',
    'navigate:overview': 'overview',
})


def compute_navigate(code: str) -> dict:
    """Không nhận URL hoặc tab tự do từ đầu vào."""
    return {'tab': NAVIGATE_TABS[code]}
