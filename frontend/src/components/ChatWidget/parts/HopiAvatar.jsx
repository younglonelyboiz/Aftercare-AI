// Ảnh đại diện HOPI dùng ở đầu khung chat và cạnh câu trả lời.
export default function HopiAvatar({ size = 28 }) {
  return <img className="chat-avatar" src="/pictures/hopi-mascot-clean.png" width={size} height={size} alt="" />;
}
