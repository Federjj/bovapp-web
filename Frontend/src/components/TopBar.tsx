import type { ReactNode } from "react";

export default function TopBar({
  title,
  eyebrow,
  action,
}: {
  title: string;
  eyebrow?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex items-end justify-between px-8 py-5 border-b border-line bg-bg">
      <div>
        {eyebrow && (
          <div className="text-xs font-semibold text-fg-3 uppercase tracking-[0.06em] mb-1">
            {eyebrow}
          </div>
        )}
        <h1 className="m-0 text-[28px] font-bold tracking-tight">{title}</h1>
      </div>
      {action}
    </div>
  );
}
