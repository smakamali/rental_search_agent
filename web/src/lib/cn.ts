import { createCn } from "cn/config";

/** Joins class names. It has to be told our sizes, or it takes `text-small` for a colour and drops the real one. */
export const cn = createCn({
  extend: { theme: { text: ["note", "small", "base", "lead", "price", "title"], radius: ["panel", "photo", "control", "small"] } },
});
