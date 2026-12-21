import NavigateCard from './NavigateCard';
import MedicationConfirmCard from './MedicationConfirmCard';
import CheckinPrefillCard from './CheckinPrefillCard';

// Thẻ thao tác do trợ lý dựng (agent không ghi gì). Bệnh nhân bấm thì mới gọi REST API sẵn có.
export default function ActionCard({ card, disabled }) {
  if (!card) return null;
  if (card.type === 'navigate') return <NavigateCard card={card} />;
  if (card.type === 'dien_checkin') return <CheckinPrefillCard card={card} />;
  if (card.type === 'xac_nhan_uong_thuoc' && card.items?.length) {
    return <MedicationConfirmCard card={card} disabled={disabled} />;
  }
  return null;
}
