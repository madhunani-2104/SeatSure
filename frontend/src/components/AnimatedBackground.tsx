const PARTICLES = [
  { top: "12%", left: "8%", size: "w-1.5 h-1.5", delay: "0s" },
  { top: "24%", left: "78%", size: "w-2 h-2", delay: "1.4s" },
  { top: "42%", left: "22%", size: "w-1 h-1", delay: "2.8s" },
  { top: "58%", left: "86%", size: "w-1.5 h-1.5", delay: "0.9s" },
  { top: "74%", left: "14%", size: "w-2 h-2", delay: "3.2s" },
  { top: "82%", left: "64%", size: "w-1 h-1", delay: "2.1s" },
  { top: "18%", left: "48%", size: "w-1 h-1", delay: "4.0s" },
  { top: "66%", left: "44%", size: "w-1.5 h-1.5", delay: "1.7s" },
];

export function AnimatedBackground() {
  return (
    <div
      aria-hidden="true"
      className="fixed inset-0 -z-10 overflow-hidden pointer-events-none select-none"
    >
      {/* Floating glowing gradient orbs */}
      <div className="absolute -top-32 -left-24 w-[28rem] h-[28rem] rounded-full bg-violet-600/20 blur-[110px] animate-orb-float" />
      <div className="absolute top-1/4 -right-28 w-[30rem] h-[30rem] rounded-full bg-blue-600/18 blur-[120px] animate-orb-float-reverse" />
      <div className="absolute -bottom-36 left-1/3 w-[26rem] h-[26rem] rounded-full bg-indigo-500/15 blur-[110px] animate-orb-float" />

      {/* Subtle architectural grid */}
      <div
        className="absolute inset-0 opacity-[0.045]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #818cf8 1px, transparent 1px), linear-gradient(to bottom, #818cf8 1px, transparent 1px)",
          backgroundSize: "56px 56px",
        }}
      />

      {/* Slowly drifting ambient particles */}
      {PARTICLES.map((p, idx) => (
        <span
          key={idx}
          style={{ top: p.top, left: p.left, animationDelay: p.delay }}
          className={`absolute rounded-full bg-violet-300/60 shadow-[0_0_10px_rgba(167,139,250,0.6)] animate-particle-drift ${p.size}`}
        />
      ))}
    </div>
  );
}
