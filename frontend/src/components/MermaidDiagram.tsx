import { useEffect, useId, useState } from 'react';
import mermaid from 'mermaid';

mermaid.initialize({
  startOnLoad: false,
  theme: 'neutral',
  securityLevel: 'strict',
  fontFamily: 'Times New Roman, serif',
});

export default function MermaidDiagram({
  code,
  fallbackSvg,
}: {
  code: string;
  fallbackSvg?: string;
}) {
  const uid = useId().replace(/:/g, '');
  const [svg, setSvg] = useState<string>('');
  const [err, setErr] = useState<string>('');

  useEffect(() => {
    let active = true;
    if (!code?.trim()) {
      setSvg(fallbackSvg || '');
      return;
    }
    mermaid
      .render(`mmd_${uid}_${Date.now()}`, code)
      .then((res) => {
        if (active) {
          setSvg(res.svg);
          setErr('');
        }
      })
      .catch(() => {
        if (active) {
          setSvg(fallbackSvg || '');
          setErr(fallbackSvg ? '' : 'Diagram syntax preview unavailable');
        }
      });
    return () => {
      active = false;
    };
  }, [code, fallbackSvg, uid]);

  if (err && !svg) {
    return <div className="p-4 text-xs text-amber-700 bg-amber-50 rounded border border-amber-200">{err}</div>;
  }

  return (
    <div
      className="bg-white border border-slate-200 rounded-lg p-3 overflow-auto flex justify-center [&>svg]:max-w-full [&>svg]:h-auto"
      dangerouslySetInnerHTML={{ __html: svg || fallbackSvg || '' }}
    />
  );
}
