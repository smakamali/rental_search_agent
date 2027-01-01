import type { Metadata } from "next";
import "@fontsource-variable/figtree";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "Home search",
  description: "Search homes to rent or buy, and see why each one fits.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
