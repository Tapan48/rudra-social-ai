"use client";

import { Sparkles, Wand2, ShieldCheck, CalendarClock } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";
import { api, session } from "@/lib/api";
import { errorMessage } from "@/lib/utils";

const DEMO = { email: "demo@rudra.ai", password: "Demo@12345" };

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState(DEMO.email);
  const [password, setPassword] = useState(DEMO.password);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function signIn(e?: React.FormEvent, creds = { email, password }) {
    e?.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.login(creds.email, creds.password);
      session.set(res.access_token, res.user);
      toast.success(`Welcome, ${res.user.name}`);
      router.replace("/dashboard");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden flex-col justify-between overflow-hidden bg-gradient-to-br from-brand-700 via-brand-600 to-fuchsia-600 p-12 text-white lg:flex">
        <div className="flex items-center gap-2 text-lg font-semibold">
          <Sparkles className="h-5 w-5" /> Rudra Social AI
        </div>
        <div className="space-y-8">
          <h2 className="max-w-md text-4xl font-semibold leading-tight">
            Generate, approve and schedule social posts — on autopilot.
          </h2>
          <ul className="space-y-4 text-white/90">
            <li className="flex gap-3">
              <Wand2 className="mt-0.5 h-5 w-5 shrink-0" /> AI captions, hashtags &amp; CTAs tailored to your brand and
              audience
            </li>
            <li className="flex gap-3">
              <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0" /> Claim checks against your verified facts + explicit
              approval before anything goes live
            </li>
            <li className="flex gap-3">
              <CalendarClock className="mt-0.5 h-5 w-5 shrink-0" /> Background publishing with scheduling, retries and
              duplicate protection
            </li>
          </ul>
        </div>
        <p className="text-xs text-white/60">Facebook &amp; Instagram publishing uses a clearly labelled mock provider.</p>
      </div>

      <div className="flex items-center justify-center p-6">
        <form onSubmit={signIn} className="w-full max-w-sm space-y-5">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
            <p className="mt-1 text-sm text-slate-500">Use the demo account to explore the platform.</p>
          </div>
          <Field label="Email" htmlFor="email">
            <Input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </Field>
          <Field label="Password" htmlFor="password">
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </Field>
          {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}
          <Button type="submit" className="w-full" loading={loading}>
            Sign in
          </Button>
          <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-600">
            <p className="font-medium text-slate-800">Demo credentials</p>
            <p className="mt-1 font-mono">
              {DEMO.email} / {DEMO.password}
            </p>
          </div>
        </form>
      </div>
    </div>
  );
}
