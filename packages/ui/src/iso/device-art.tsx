"use client";

import { type Device, devices, deviceScene } from "./devices";
import type { Scene } from "./engine";
import { IsoPicture } from "./picture";

const scenes = new Map<string, Scene>();

export function DeviceArt({ device, className = "" }: { device: Device; className?: string }) {
  let scene = scenes.get(device);
  if (!scene) {
    scene = deviceScene([device in devices ? device : "board"]);
    scenes.set(device, scene);
  }
  return <IsoPicture scene={scene} className={`device-art ${className}`} />;
}
