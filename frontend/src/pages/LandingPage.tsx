import {
  ArrowRight,
  CheckCircle2,
  Lock,
  Mail,
  MapPin,
  Search,
  ShieldCheck,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { useAuth } from "@/features/auth/AuthContext";

export function LandingPage() {
  const { user } = useAuth();
  const [searchQuery, setSearchQuery] = useState("");
  const navigate = useNavigate();

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    navigate(q ? `/search?search=${encodeURIComponent(q)}` : "/search");
  };

  return (
    <div className="min-h-screen bg-white text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur-xs">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white shadow-xs">
              RG
            </div>
            <div>
              <span className="text-base font-semibold tracking-tight text-slate-900">RecoverGrid</span>
              <span className="ml-2 hidden rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 sm:inline-block">
                AI Lost &amp; Found
              </span>
            </div>
          </Link>

          <nav className="hidden items-center gap-7 text-sm font-medium text-slate-600 md:flex">
            <Link to="/search" className="text-indigo-600 hover:text-indigo-700">
              Public Search
            </Link>
            <a href="#how-it-works" className="hover:text-slate-900">
              How It Works
            </a>
            <a href="#features" className="hover:text-slate-900">
              Trust &amp; Security
            </a>
          </nav>

          <div className="flex items-center gap-2.5">
            {user ? (
              <Link to="/dashboard">
                <Button>Open Workspace</Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost">Sign In</Button>
                </Link>
                <Link to="/register">
                  <Button>Create Account</Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <section className="border-b border-slate-200/70 bg-slate-50/70 py-16 lg:py-24">
        <div className="mx-auto max-w-5xl px-4 text-center sm:px-6 lg:px-8">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
            <Sparkles className="h-3.5 w-3.5" /> Multimodal AI Matching • Human-Verified Ownership
          </span>

          <h1 className="mt-6 text-4xl font-bold tracking-tight text-slate-900 sm:text-5xl">
            Smart Lost &amp; Found Recovery with Location-Aware AI Matching
          </h1>

          <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg">
            Search reported items publicly without signing in, contact reporters via Gmail, or sign in to submit photos
            and receive AI-ranked visual and semantic matches near your location.
          </p>

          <div className="mx-auto mt-9 max-w-2xl rounded-2xl border border-slate-200 bg-white p-2.5 shadow-sm">
            <form onSubmit={handleSearch} className="flex flex-col gap-2.5 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                <Input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search lost or found items (e.g., black wallet, Samsung phone, keys)..."
                  className="h-11 border-0 bg-slate-50 pl-10 focus:bg-white"
                />
              </div>
              <Button type="submit" size="lg" className="sm:px-6">
                Search Public Directory
              </Button>
            </form>
          </div>

          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            <Link to={user ? "/submit/lost" : "/register"}>
              <Button size="lg">
                Report a Lost Item <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to={user ? "/submit/found" : "/register"}>
              <Button variant="outline" size="lg">
                Report a Found Item
              </Button>
            </Link>
            <Link to="/search">
              <Button variant="ghost" size="lg">
                Browse Search Filters
              </Button>
            </Link>
          </div>

          <div className="mt-10 flex flex-wrap items-center justify-center gap-x-8 gap-y-3 text-xs font-medium text-slate-500">
            <span className="flex items-center gap-1.5">
              <Lock className="h-3.5 w-3.5 text-indigo-600" /> Private Verification Details Hidden
            </span>
            <span className="flex items-center gap-1.5">
              <MapPin className="h-3.5 w-3.5 text-indigo-600" /> Automatic Map Area Detection
            </span>
            <span className="flex items-center gap-1.5">
              <Mail className="h-3.5 w-3.5 text-indigo-600" /> Direct Reporter Messaging &amp; Gmail
            </span>
          </div>
        </div>
      </section>

      <section id="how-it-works" className="py-16 lg:py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">Workflow</span>
            <h2 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              How Recovery Works
            </h2>
            <p className="mt-2 text-sm text-slate-600 sm:text-base">
              Built around privacy-safe public discovery, multimodal vector matching, and human verification.
            </p>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            <Card className="border-slate-200/90">
              <CardContent className="pt-6">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <Search className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-slate-900">1. Search Publicly &amp; Message</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  Anyone can search matching reports without an account and send details directly to the owner or finder via Gmail.
                </p>
              </CardContent>
            </Card>

            <Card className="border-slate-200/90">
              <CardContent className="pt-6">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <UploadCloud className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-slate-900">2. Submit Photos &amp; AI Indexing</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  Signed-in members upload photos and descriptions. CLIP, YOLO, and Sentence Transformers rank likely opposite-type candidates.
                </p>
              </CardContent>
            </Card>

            <Card className="border-slate-200/90">
              <CardContent className="pt-6">
                <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
                  <ShieldCheck className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-slate-900">3. Human Claim Verification</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  Claimants submit private proof. Authorized staff verify ownership against hidden attributes and confirm the handover.
                </p>
              </CardContent>
            </Card>
          </div>
        </div>
      </section>

      <section id="features" className="border-t border-slate-200/70 bg-slate-50/70 py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <h2 className="text-2xl font-bold tracking-tight text-slate-900">Enterprise Reliability &amp; Privacy</h2>
          <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {[
              {
                icon: MapPin,
                title: "Nearest-Location Focus",
                text: "Regular members automatically see lost items nearest their detected area rather than distant clutter.",
              },
              {
                icon: Sparkles,
                title: "Explainable AI Signals",
                text: "Every candidate lists visual, semantic text, location, category, and date compatibility breakdowns.",
              },
              {
                icon: Lock,
                title: "Private Evidence Vault",
                text: "EXIF GPS metadata is stripped on upload and private claim evidence uses expiring signed delivery.",
              },
              {
                icon: CheckCircle2,
                title: "Immutable Audit Trail",
                text: "Every LangGraph workflow run, claim decision, and recovery confirmation is recorded in PostgreSQL.",
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Card key={item.title}>
                  <CardContent className="pt-6">
                    <Icon className="h-5 w-5 text-indigo-600" />
                    <h3 className="mt-3 text-sm font-semibold text-slate-900">{item.title}</h3>
                    <p className="mt-1.5 text-sm leading-relaxed text-slate-600">{item.text}</p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-200 bg-white py-8">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-4 px-4 text-sm text-slate-500 sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <div>
            <span className="font-semibold text-slate-800">RecoverGrid</span> — AI-Assisted Lost &amp; Found Platform
          </div>
          <div className="flex gap-6">
            <Link to="/search" className="hover:text-slate-800">
              Public Search
            </Link>
            <a href="#how-it-works" className="hover:text-slate-800">
              Privacy &amp; Verification
            </a>
            <a href="mailto:lostfound@centralhub.org" className="hover:text-slate-800">
              Support
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
