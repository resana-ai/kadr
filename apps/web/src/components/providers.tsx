"use client";

import { ToastProvider } from "@resana/ui/toast";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type AbstractIntlMessages, NextIntlClientProvider } from "next-intl";
import { type ReactNode, useState } from "react";

export function Providers({
  children,
  closeLabel,
  locale,
  messages,
}: {
  children: ReactNode;
  closeLabel: string;
  locale: string;
  messages: AbstractIntlMessages;
}) {
  return (
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
      <QueryScope>
        <ToastProvider closeLabel={closeLabel}>{children}</ToastProvider>
      </QueryScope>
    </NextIntlClientProvider>
  );
}

export function QueryScope({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { staleTime: 15_000, refetchOnWindowFocus: false, retry: 1 },
          mutations: { retry: 0 },
        },
      }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
