"use client";

import { useEffect, useRef, useState } from "react";

interface PixiHero3DProps {
  variant?: "banner" | "panel" | "hero";
}

function SvgDomeFallback({ variant }: { variant: "banner" | "panel" | "hero" }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 260 150"
      style={{
        position: "absolute",
        right: variant === "banner" ? 20 : variant === "hero" ? "50%" : -12,
        transform: variant === "hero" ? "translateX(50%)" : undefined,
        bottom: variant === "hero" ? 24 : -6,
        height: variant === "banner" ? 140 : variant === "hero" ? 240 : 210,
        width: variant === "banner" ? 245 : variant === "hero" ? 380 : 360,
        opacity: variant === "hero" ? 0.28 : variant === "banner" ? 0.18 : 0.14,
        pointerEvents: "none",
      }}
    >
      <path
        d="M40 148 V98 H220 V148 M65 98 V74 H195 V98 M96 74 C96 38, 164 38, 164 74 M130 38 V16 M124 22 H136 M80 98 V148 M110 98 V148 M150 98 V148 M180 98 V148"
        fill="none"
        stroke="#d4f3ec"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="130" cy="14" r="3.5" fill="#d4f3ec" />
    </svg>
  );
}

export function PixiHero3D({ variant = "banner" }: PixiHero3DProps) {
  const hostRef = useRef<HTMLDivElement | null>(null);
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !hostRef.current) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      setFallback(true);
      return;
    }

    let cancelled = false;
    let pointerX = 0;
    let pointerY = 0;
    let destroyFn: (() => void) | null = null;

    const onMove = (e: PointerEvent) => {
      const w = window.innerWidth || 1;
      const h = window.innerHeight || 1;
      pointerX = (e.clientX / w - 0.5) * 0.6;
      pointerY = (e.clientY / h - 0.5) * 0.4;
    };
    window.addEventListener("pointermove", onMove, { passive: true });

    (async () => {
      try {
        const [{ Application }, pixi3d] = await Promise.all([
          import("pixi.js"),
          import("@pixi/3d"),
        ]);
        if (cancelled || !hostRef.current) return;

        const container = hostRef.current;
        const app = new Application();
        await app.init({
          backgroundAlpha: 0,
          antialias: true,
          resizeTo: container,
          preference: "webgl",
        });

        if (cancelled || !hostRef.current) {
          app.destroy(true);
          return;
        }

        container.innerHTML = "";
        container.appendChild(app.canvas);
        app.canvas.style.width = "100%";
        app.canvas.style.height = "100%";
        app.canvas.style.display = "block";

        const view3d = new pixi3d.View3D({
          autoResize: true,
          environment: {
            skyColor: 0x3b82f6,
            groundColor: 0x0f172a,
          },
        });
        app.stage.addChild(view3d);

        // Soft key + ambient lighting in Tender Intelligence teal palette
        const sun = new pixi3d.DirectionalLight();
        sun.position.set(4, 6, 5);
        view3d.root.addChild(sun);

        const ambient = new pixi3d.AmbientLight();
        view3d.root.addChild(ambient);

        // Central sculpted icosahedron (sized & pulled back to fit cleanly inside container)
        const baseZ = variant === "banner" ? -2.8 : variant === "hero" ? -2.2 : -1.8;
        const baseX = variant === "banner" ? 0.9 : 0;
        const core = new pixi3d.Mesh3D({
          geometry: new pixi3d.IcosahedronGeometry({
            radius: variant === "banner" ? 0.42 : variant === "hero" ? 0.68 : 0.62,
            detail: 1,
          }),
          material: new pixi3d.Material3D({
            baseColor: [0.38, 0.65, 0.98, 0.96],
            metallic: 0.45,
            roughness: 0.22,
          }),
        });
        core.position.set(baseX, 0, baseZ);
        view3d.root.addChild(core);

        // Orbiting document cubes (representing tenders / PDFs / certificates)
        const nodes: Array<{
          mesh: InstanceType<typeof pixi3d.Mesh3D>;
          angle: number;
          radius: number;
          height: number;
          speed: number;
        }> = [];
        const nodeConfigs = [
          { angle: 0, radius: variant === "banner" ? 0.92 : 1.25, height: 0.18, speed: 0.008, color: [0.98, 0.75, 0.14, 0.95] as [number, number, number, number] },
          { angle: 2.1, radius: variant === "banner" ? 0.82 : 1.15, height: -0.22, speed: 0.011, color: [0.22, 0.74, 0.97, 0.95] as [number, number, number, number] },
          { angle: 4.2, radius: variant === "banner" ? 0.98 : 1.35, height: 0.06, speed: 0.006, color: [0.2, 0.83, 0.6, 0.95] as [number, number, number, number] },
        ];
        for (const cfg of nodeConfigs) {
          const cube = new pixi3d.Mesh3D({
            geometry: new pixi3d.CubeGeometry({
              width: variant === "banner" ? 0.18 : 0.24,
              height: variant === "banner" ? 0.24 : 0.32,
              depth: 0.08,
            }),
            material: new pixi3d.Material3D({
              baseColor: cfg.color,
              metallic: 0.3,
              roughness: 0.28,
            }),
          });
          view3d.root.addChild(cube);
          nodes.push({ mesh: cube, ...cfg });
        }

        let t = 0;
        app.ticker.add((ticker) => {
          const dt = ticker.deltaTime || 1;
          t += 0.015 * dt;
          core.rotation.y += 0.009 * dt;
          core.rotation.x += (pointerY * 0.45 - core.rotation.x) * 0.05;
          core.rotation.z += (pointerX * 0.35 - core.rotation.z) * 0.05;

          for (const n of nodes) {
            const a = n.angle + t * (n.speed * 100);
            n.mesh.position.set(
              baseX + Math.cos(a) * n.radius,
              n.height + Math.sin(a * 1.4) * 0.14,
              baseZ + Math.sin(a) * (n.radius * 0.45),
            );
            n.mesh.rotation.y = -a;
            n.mesh.rotation.x += 0.012 * dt;
          }
        });

        destroyFn = () => {
          try {
            app.destroy(true);
          } catch {
            // Safe ignore on route teardown
          }
        };
      } catch {
        if (!cancelled) setFallback(true);
      }
    })();

    return () => {
      cancelled = true;
      window.removeEventListener("pointermove", onMove);
      destroyFn?.();
    };
  }, [variant]);

  if (fallback) {
    return <SvgDomeFallback variant={variant} />;
  }

  return (
    <div
      ref={hostRef}
      aria-hidden="true"
      style={{
        position: "absolute",
        right: variant === "banner" ? 0 : 0,
        top: 0,
        bottom: 0,
        width: variant === "banner" ? "44%" : "100%",
        opacity: variant === "hero" ? 0.98 : variant === "banner" ? 0.9 : 0.45,
        pointerEvents: "none",
        zIndex: 0,
      }}
    />
  );
}
