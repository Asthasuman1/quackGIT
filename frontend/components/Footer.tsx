
import Image from "next/image";
import { GitBranch } from "lucide-react";

export default function Footer() {
  return (
    <footer className="relative overflow-hidden border-t border-white/10 bg-[#090909]">

      {/* Main footer links */}
      <div className="mx-auto grid max-w-7xl grid-cols-2 gap-10 px-6 pb-16 pt-16 md:grid-cols-4">

        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-white">Product</h3>
          <div className="flex flex-col gap-3 text-sm text-zinc-500">
            <a href="#features" className="hover:text-orange-400">Features</a>
            <a href="#workflow" className="hover:text-orange-400">Workflow</a>
            <a href="#features" className="hover:text-orange-400">Repository Analysis</a>
          </div>
        </div>

        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-white">Resources</h3>
          <div className="flex flex-col gap-3 text-sm text-zinc-500">
            <a href="#faq" className="hover:text-orange-400">FAQ</a>
            <a href="https://github.com/Asthasuman1/quackGIT"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-orange-400">
              GitHub
            </a>
          </div>
        </div>

        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-white">Developers</h3>
          <div className="flex flex-col gap-3 text-sm text-zinc-500">
            <a href="#workflow" className="hover:text-orange-400">How it works</a>
            <a href="https://github.com/Asthasuman1/quackGIT"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-orange-400">
              Open Source
            </a>
          </div>
        </div>

        <div className="space-y-4">
          <h3 className="text-sm font-semibold text-white">Connect</h3>
          <div className="flex flex-col gap-3 text-sm text-zinc-500">
            <a href="https://github.com/Asthasuman1/quackGIT"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-orange-400">
              GitHub Repository
            </a>
            <a href="#faq" className="hover:text-orange-400">Support</a>
          </div>
        </div>
      </div>

      {/* Oversized brand signature */}
      <div className="relative mx-auto flex w-full max-w-[1600px] flex-col items-center overflow-hidden px-4">

        {/* Fox symbol */}
        <div className="relative z-10 mb-4 flex h-28 w-28 items-center justify-center">
          <div className="absolute inset-0 rounded-full bg-orange-500/10 blur-2xl" />
          <Image
            src="/quackgit-logo.png"
            alt="quackGIT fox"
            width={96}
            height={96}
            className="relative object-contain"
          />
        </div>

        {/* Giant wordmark */}
        <div
          aria-label="quackGIT"
          className="select-none whitespace-nowrap text-center text-[17vw] font-black leading-[0.85] tracking-[-0.075em] text-transparent"
          style={{
            WebkitTextStroke: "1px rgba(249,115,22,0.28)",
            backgroundImage:
              "linear-gradient(to bottom, rgba(249,115,22,0.10), transparent 85%)",
            backgroundClip: "text",
            WebkitBackgroundClip: "text",
          }}
        >
          quackGIT
        </div>

        <p className="mb-12 mt-7 text-center text-[10px] font-medium tracking-[0.35em] text-zinc-600">
          PREDICTING TOMORROW'S BUGS, TODAY.
        </p>
      </div>

      {/* Bottom legal bar */}
      <div className="border-t border-white/[0.08]">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-4 px-6 py-7 text-xs text-zinc-500 sm:flex-row">

          <div className="flex items-center gap-6">
            <a href="#faq" className="hover:text-orange-400">FAQ</a>
            <a
              href="https://github.com/Asthasuman1/quackGIT"
              target="_blank"
              rel="noopener noreferrer"
              className="hover:text-orange-400"
            >
              GitHub
            </a>
          </div>

          <div className="flex items-center gap-4">
            <a
              href="https://github.com/Asthasuman1/quackGIT"
              target="_blank"
              rel="noopener noreferrer"
              aria-label="GitHub"
              className="hover:text-orange-400"
            >
              <GitBranch size={17} />
            </a>
            <span>© {new Date().getFullYear()} quackGIT. All rights reserved.</span>
          </div>
        </div>
      </div>
    </footer>
  );
}
