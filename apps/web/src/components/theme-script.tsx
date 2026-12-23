const script = `(function(){try{document.documentElement.dataset.theme=localStorage.getItem("kadr-theme")==="light"?"light":"dark"}catch(e){}})()`;

export function ThemeScript() {
  return <script dangerouslySetInnerHTML={{ __html: script }} />;
}
