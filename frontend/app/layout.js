import "./style.css";
export const metadata = { title: "GrowNest • Journey workspace" };
export default function Layout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
