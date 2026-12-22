import type { ReactNode } from "react";
import { DeviceArt } from "./iso/device-art";
import type { Device } from "./iso/devices";
import { wordsOf } from "./section-title";
import { topicDevice } from "./topics";

export function PageArt({ title, description, device, otherwise }: { title: ReactNode; description?: ReactNode; device?: Device | false; otherwise?: ReactNode }) {
  const chosen = device ?? topicDevice(wordsOf(title)) ?? topicDevice(wordsOf(description));
  return chosen ? <DeviceArt device={chosen} className="device-art-page" /> : otherwise;
}

export function PageTitle({ children, className = "", device, center }: { children: ReactNode; className?: string; device?: Device | false; center?: boolean }) {
  const chosen = device ?? topicDevice(wordsOf(children)) ?? "review";
  return (
    <div className={`page-title ${className}`} data-center={center || undefined}>
      <h1>{children}</h1>
      {chosen ? <DeviceArt device={chosen} className="device-art-title" /> : null}
    </div>
  );
}
