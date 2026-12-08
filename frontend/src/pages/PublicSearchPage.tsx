import { Link, useSearchParams } from "react-router-dom";
import { PublicSearchSection } from "@/components/PublicSearchSection";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthContext";

export function PublicSearchPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const initialSearch = params.get("search") || "";

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-xs">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
              RG
            </div>
            <span className="text-base font-semibold tracking-tight text-slate-900">RecoverGrid</span>
          </Link>
          <div className="flex items-center gap-2.5">
            <Link to="/">
              <Button variant="ghost" size="sm">
                Home
              </Button>
            </Link>
            {user ? (
              <Link to="/dashboard">
                <Button size="sm">Open Workspace</Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">
                    Sign In
                  </Button>
                </Link>
                <Link to="/register">
                  <Button size="sm">Report an Item</Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <PublicSearchSection initialSearch={initialSearch} />
      </main>
    </div>
  );
}
