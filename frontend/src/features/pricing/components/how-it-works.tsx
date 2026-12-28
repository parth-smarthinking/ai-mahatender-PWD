import type { Dictionary } from "@/i18n/dictionaries";

import { Icon, type IconName } from "./icon";

const steps = [
  { key: "upload", icon: "upload", colours: "bg-success-soft text-success", tile: "pk-icon-green" },
  { key: "rank", icon: "rank", colours: "bg-accent text-accent-foreground", tile: "pk-icon-teal" },
] as const satisfies readonly { key: string; icon: IconName; colours: string; tile: string }[];

/** The two steps of the price evaluation, in a row. */
export function HowItWorks({ dict }: { dict: Dictionary }) {
  const h = dict.priceEval.how;
  return (
    <div className="grid grid-cols-2 gap-3">
      {steps.map(({ key, icon, colours, tile }) => (
        <div key={key} className={`flex flex-col gap-2 rounded-[0.875rem] px-4 py-3.5 text-[0.8125rem] leading-[1.45] ${colours}`}>
          <span className={`pk-icon pr-iconSmall ${tile}`}>
            <Icon name={icon} size={1.125} />
          </span>
          <b className="text-[0.84375rem]">{h[key].title}</b>
          <span>{h[key].text}</span>
        </div>
      ))}
    </div>
  );
}
