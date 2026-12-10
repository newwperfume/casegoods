import React from 'react';
import { ArrowRight } from 'lucide-react';
import { ASSETS } from '../assets/index.ts';
import { ProposedPageId } from './ProposedStudio.tsx';
import {
  MortiseWallController,
  MortiseWallToolbar,
  PillarColorKey,
} from './MortiseWallSystem.tsx';

interface FrontCoverOptionsProps {
  onNavigate: (page: ProposedPageId) => void;
  wall: MortiseWallController;
}

export const FrontCoverOptions: React.FC<FrontCoverOptionsProps> = ({
  onNavigate,
  wall,
}) => {
  const triggerPillarAccent = (
    pillar: PillarColorKey,
    el: HTMLElement | null
  ) => {
    if (el && typeof window !== 'undefined') {
      const rect = el.getBoundingClientRect();
      wall.setActivePillar(pillar, {
        x: (rect.left + rect.width * 0.5) / Math.max(1, window.innerWidth),
        y: (rect.top + rect.height * 0.5) / Math.max(1, window.innerHeight),
      });
    } else {
      wall.setActivePillar(pillar, { x: 0.5, y: 0.58 });
    }
  };

  return (
    <section
      id="hero-center-stack"
      aria-label="casegoods — handcrafted in omaha"
      className="w-full max-w-[780px] mx-auto min-h-[calc(100dvh-24px)] md:min-h-0 flex flex-col justify-between md:justify-start gap-2.5 md:gap-5"
    >
      {/* Top Lockup: Logo + Thin Black Line + Black Statement Box */}
      <div data-wall-top-bound className="w-full flex flex-col gap-2.5 md:gap-5">
        {/* 1. Full-Width Logo */}
        <div className="w-full ui-surface">
          <img
            src={ASSETS.brand.logoFull}
            srcSet={ASSETS.brand.logoFullSrcSet}
            sizes="(max-width: 780px) 100vw, 780px"
            width={1560}
            height={368}
            decoding="sync"
            fetchPriority="high"
            alt="casegoods — maker of things"
            className="w-full h-auto block select-none"
            referrerPolicy="no-referrer"
          />
        </div>

        {/* 2. Full-Width Thin Black Divider Line */}
        <div
          className="w-full h-[1px] bg-black ui-surface"
          aria-hidden="true"
        />

        {/* 3. Full-Width Black Statement Box */}
        <div className="@container ui-surface w-full bg-black text-white border-[1.5px] border-black rounded-[9px] py-3 md:py-5 px-3 md:px-5 text-center overflow-hidden flex items-center justify-center">
          <h1 className="w-full text-[3.45cqw] font-light tracking-[0.02em] capitalize text-white leading-none whitespace-nowrap select-none">
            We Make The Things That Have Never Been Made Before
          </h1>
        </div>
      </div>

      {/* Bottom Dock on Mobile (Normal Flow on Desktop): 3 Studio Buttons + Object Bar */}
      <div data-wall-bottom-bound className="w-full mt-auto md:mt-0 pb-1 md:pb-0 flex flex-col gap-2.5 md:gap-5 relative z-30">
        {/* 4. 3-Column Horizontal Bauhaus Entry Doors */}
        <div className="w-full grid grid-cols-3 gap-2 md:gap-3.5">
          <button
            type="button"
            onClick={() => onNavigate('methodology')}
            onMouseEnter={(e) => triggerPillarAccent('01', e.currentTarget)}
            onFocus={(e) => triggerPillarAccent('01', e.currentTarget)}
            className="ui-surface bg-[#EF6922] text-black border border-black rounded-[8px] md:rounded-[9px] px-2.5 py-2.5 md:p-4 flex items-center justify-between gap-1 text-left hover:bg-black hover:text-white transition-colors cursor-pointer group"
          >
            <div className="min-w-0">
              <div className="hidden md:block text-[0.88rem] tracking-cad capitalize font-medium opacity-85 leading-tight truncate">
                Design &amp; Methodology
              </div>
              <div className="text-[0.90rem] md:text-[1.12rem] tracking-cad capitalize font-medium md:mt-0.5 leading-tight truncate">
                <span className="md:hidden">Studio</span>
                <span className="hidden md:inline">Enter Studio</span>
              </div>
            </div>
            <ArrowRight className="w-3.5 h-3.5 md:w-4 md:h-4 shrink-0 transition-transform group-hover:translate-x-1" />
          </button>

          <button
            type="button"
            onClick={() => onNavigate('work')}
            onMouseEnter={(e) => triggerPillarAccent('02', e.currentTarget)}
            onFocus={(e) => triggerPillarAccent('02', e.currentTarget)}
            className="ui-surface bg-[#27AAE0] text-black border border-black rounded-[8px] md:rounded-[9px] px-2.5 py-2.5 md:p-4 flex items-center justify-between gap-1 text-left hover:bg-black hover:text-white transition-colors cursor-pointer group"
          >
            <div className="min-w-0">
              <div className="hidden md:block text-[0.88rem] tracking-cad capitalize font-medium opacity-85 leading-tight truncate">
                Selected Work
              </div>
              <div className="text-[0.90rem] md:text-[1.12rem] tracking-cad capitalize font-medium md:mt-0.5 leading-tight truncate">
                <span className="md:hidden">Work</span>
                <span className="hidden md:inline">3D Renders &amp; 2D CAD</span>
              </div>
            </div>
            <ArrowRight className="w-3.5 h-3.5 md:w-4 md:h-4 shrink-0 transition-transform group-hover:translate-x-1" />
          </button>

          <button
            type="button"
            onClick={() => onNavigate('visualizer')}
            onMouseEnter={(e) => triggerPillarAccent('06', e.currentTarget)}
            onFocus={(e) => triggerPillarAccent('06', e.currentTarget)}
            className="ui-surface bg-[#FDCB33] text-black border border-black rounded-[8px] md:rounded-[9px] px-2.5 py-2.5 md:p-4 flex items-center justify-between gap-1 text-left hover:bg-black hover:text-white transition-colors cursor-pointer group"
          >
            <div className="min-w-0">
              <div className="hidden md:block text-[0.88rem] tracking-cad capitalize font-medium opacity-85 leading-tight truncate">
                Concept Visualizer
              </div>
              <div className="text-[0.90rem] md:text-[1.12rem] tracking-cad capitalize font-medium md:mt-0.5 leading-tight truncate">
                <span className="md:hidden">Visualize</span>
                <span className="hidden md:inline">Build Your Idea</span>
              </div>
            </div>
            <ArrowRight className="w-3.5 h-3.5 md:w-4 md:h-4 shrink-0 transition-transform group-hover:translate-x-1" />
          </button>
        </div>

        {/* 5. Bottom Modular Wall Bar */}
        <MortiseWallToolbar controller={wall} />
      </div>
    </section>
  );
};
