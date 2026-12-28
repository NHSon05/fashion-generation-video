// Which images a "Thay đồ" prompt asks for. Same rules as IMAGE_REF and IMAGE_OUT in gpu/fashion.py.
const L = "[\\p{L}\\d_]";
const word = "\\[?(?:ảnh|hình|image|picture)\\s*(?:thứ|số|#)?\\s*";
const num = `\\d\\]?(?!${L}|\\s*người)`;
const ref =
  `(?<!${L})${word}${num}(?:\\s*(?:và|and|&|\\+)\\s*${word}${num}` +
  `|\\s*(?:và|and|[&+,])\\s*(?:${word})?${num}(?=\\s*(?:[,.;&+\\n]|và|and|$)))*`;
const refs = new RegExp(ref, "giu");
const outs = new RegExp(
  `(?<!${L})(?:(?:không|đừng|don't|do not)\\s+(?:dùng|sử dụng|mặc|lấy|use|wear)|bỏ|trừ|thay vì(?:\\s+mặc)?` +
    `|except|without|ignore|instead of|not)(?!${L})(?:(?!(?<!${L})(?:và|and|rồi|mặc|wear)(?!${L}))[^.,;\\n])*?${ref}`,
  "giu",
);
const digits = (text: string, pattern: RegExp) =>
  (text.match(pattern) || []).flatMap((m) => (m.match(/\d/g) || []).map(Number));

/** Every image number in the prompt. */
export const mentioned = (prompt: string) => digits(prompt.normalize("NFC"), refs);

/** The images WearAct will get: the ones asked for, or all of them, minus the ones left out. */
export function chosen(count: number, prompt: string) {
  const text = prompt.normalize("NFC"), out = digits(text, outs);
  const every = Array.from({ length: count }, (_, i) => i + 1);
  const named = digits(text.replace(outs, ""), refs);
  const asked = every.filter((n) => named.includes(n));
  return (asked.length ? asked : every).filter((n) => !out.includes(n));
}
