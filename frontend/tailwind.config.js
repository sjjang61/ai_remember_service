/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // 배경 — 따뜻한 크림/아이보리
        cream: { 50: "#FFFCF9", DEFAULT: "#F8F2EC", 100: "#F3EBE3", 200: "#EADFD5", 300: "#DDCFC2" },
        ivory: { DEFAULT: "#FAF7F2", 100: "#F5F1EA", 200: "#ECE6DC" },
        // 글자 — 웜 그레이 (500 이상은 크림 배경에서 WCAG AA 4.5:1 이상)
        warm: { 300: "#C9C1B6", 400: "#A69D92", 500: "#6F665D", 600: "#5F5850", 700: "#463F38", 800: "#2F2A25" },
        // 주요 행동 — 더스티 로즈 (600 위 흰 글자 4.78:1)
        rose: {
          50: "#FBF1EF", 100: "#F4E1DC", 200: "#E9C8C1", 300: "#D9A9A1",
          400: "#C98E87", 500: "#B97770", 600: "#A2615B", 700: "#874E49",
        },
        // 내 말풍선·보내기 — 세이지 그린 (600 위 흰 글자 4.54:1)
        sage: { 50: "#F0F3ED", 100: "#DFE6DA", 200: "#C5D0BE", 400: "#8C9C84", 500: "#74856C", 600: "#6A7B62", 700: "#55634F" },
        calm: { 50: "#EEF3F7", 100: "#DCE6EE", 400: "#7C98AF", 500: "#5C7A93", 600: "#466178", 700: "#36505F" },
        care: { 50: "#FBEFEC", 600: "#9B3B2E", 700: "#7F2E23" },
      },
      fontFamily: {
        sans: ["Pretendard Variable", "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", "system-ui", "sans-serif"],
        // 인용 문구용 손글씨체
        hand: ["Nanum Pen Script", "Pretendard Variable", "cursive"],
      },
      boxShadow: {
        soft: "0 6px 24px -8px rgba(120, 90, 70, 0.18)",
        float: "0 10px 30px -10px rgba(120, 90, 70, 0.28)",
      },
      borderRadius: { "4xl": "2rem" },
    },
  },
  plugins: [],
};
