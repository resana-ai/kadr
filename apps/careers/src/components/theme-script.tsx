const script = `(function(){try{document.documentElement.dataset.theme=localStorage.getItem("kadr-theme")==="light"?"light":"dark"}catch(e){}})()`;

export function ThemeScript({ nonce }: { nonce?: string }) {
  return <script nonce={nonce} dangerouslySetInnerHTML={{ __html: script }} />;
}
