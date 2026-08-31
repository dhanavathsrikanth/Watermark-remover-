"use client";

import { validateAccountEmail } from "@/lib/emailValidation";
import { createContext, useContext, useEffect, useState, ReactNode } from "react";

export type Plan = "free" | "pro";

export interface User {
  id: string;
  email: string;
  plan: Plan;
  name?: string;
}

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (email: string, password: string, name?: string) => Promise<void>;
  logout: () => void;
  upgradeToPro: () => void; // stub – opens billing
}

const AuthContext = createContext<AuthState | null>(null);

const STORAGE_KEY = "sanstrace-user";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) setUser(JSON.parse(raw));
    } catch {}
    setLoading(false);
  }, []);

  const persist = (u: User | null) => {
    setUser(u);
    if (u) localStorage.setItem(STORAGE_KEY, JSON.stringify(u));
    else localStorage.removeItem(STORAGE_KEY);
  };

  const login = async (email: string, _password: string) => {
    const err = validateAccountEmail(email);
    if (err) throw new Error(err);
    // Stub: replace with Supabase / real auth
    await new Promise((r) => setTimeout(r, 600));
    const u: User = {
      id: "user_" + Date.now(),
      email,
      plan: "free",
      name: email.split("@")[0],
    };
    persist(u);
  };

  const signup = async (email: string, password: string, name?: string) => {
    await login(email, password);
    if (name && user) persist({ ...user, name });
  };

  const logout = () => persist(null);

  const upgradeToPro = async () => {
    if (!user) return;
    const edgeCheckout = process.env.NEXT_PUBLIC_SUPABASE_URL
      ? `${process.env.NEXT_PUBLIC_SUPABASE_URL}/functions/v1/create-checkout`
      : null;
    if (edgeCheckout) {
      try {
        const res = await fetch(edgeCheckout, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            apikey: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY || "",
          },
          body: JSON.stringify({ email: user.email }),
        });
        const data = await res.json();
        if (data.checkout_url) {
          window.location.href = data.checkout_url;
          return;
        }
      } catch {
        /* fall through */
      }
    }
    const dodoCheckout = process.env.NEXT_PUBLIC_DODO_CHECKOUT_URL;
    if (dodoCheckout) {
      window.location.href = dodoCheckout;
      return;
    }
    // Demo: activate on backend + local state
    const api = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
    try {
      await fetch(`${api}/billing/activate-demo`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: user.email }),
      });
    } catch {
      /* backend may be down in pure UI demo */
    }
    const upgraded = { ...user, plan: "pro" as Plan };
    persist(upgraded);
    alert("Pro activated (demo). Configure Dodo checkout + webhooks for production.");
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, signup, logout, upgradeToPro }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
