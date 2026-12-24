import { Globe, Link2, Megaphone, Send } from "lucide-react";
import { PlatformIcon, platformOf } from "@resana/ui/platform-icon";
import { ResanaMark } from "@resana/ui/product-icon";

export function ChannelIcon({ channel, className = "size-4", size = 20 }: { channel: string; className?: string; size?: number }) {
  if (channel === "resana") return <ResanaMark className="h-4 w-3" />;
  if (channel === "careers") return <Globe className={className} strokeWidth={1.75} aria-hidden />;
  const platform = platformOf(channel.split(":").at(-1));
  if (platform) return <PlatformIcon name={platform} size={size} className="rounded-md" />;
  if (channel.startsWith("own_channel")) return <Send className={className} strokeWidth={1.75} aria-hidden />;
  if (channel === "karboom") return <Megaphone className={className} strokeWidth={1.75} aria-hidden />;
  return <Link2 className={className} strokeWidth={1.75} aria-hidden />;
}
