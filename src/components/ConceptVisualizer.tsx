import React, { useRef, useState, useEffect } from 'react';
import {
  Upload,
  X,
  Download,
  Maximize2,
  ArrowRight,
  RefreshCw,
  Check,
  Image as ImageIcon,
  MessageSquare,
  Mail,
  FolderOpen,
} from 'lucide-react';
import { ASSETS } from '../assets/index.ts';
import {
  renderWatermarkedSheet,
  downloadWatermarkedSheet,
} from '../utils/watermarkSheet.ts';
import { useAuth } from '../context/AuthContext.tsx';

/**
 * Loads /assets/aistudio/IMG_4823_b2889f31.JPG, strips out the checkerboard background
 * pixels, and tightly crops to the isometric 3D wireframe cube so it renders cleanly.
 */
const ProcessedCubeIcon: React.FC<{ src: string; className?: string }> = ({
  src,
  className = 'w-4 h-4 object-contain shrink-0',
}) => {
  const [cleanDataUrl, setCleanDataUrl] = useState<string>(src);

  useEffect(() => {
    let active = true;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      try {
        const w = img.naturalWidth;
        const h = img.naturalHeight;
        const canvas = document.createElement('canvas');
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.drawImage(img, 0, 0);
        const imgData = ctx.getImageData(0, 0, w, h);
        const d = imgData.data;

        let minX = w;
        let minY = h;
        let maxX = 0;
        let maxY = 0;

        for (let y = 0; y < h; y++) {
          for (let x = 0; x < w; x++) {
            const idx = (y * w + x) * 4;
            const lum = (d[idx] + d[idx + 1] + d[idx + 2]) / 3;
            if (lum > 175) {
              d[idx + 3] = 0;
            } else {
              const alpha = Math.min(255, Math.max(0, Math.round(((195 - lum) / 155) * 255)));
              d[idx] = 0;
              d[idx + 1] = 0;
              d[idx + 2] = 0;
              d[idx + 3] = alpha;
              if (alpha > 25) {
                if (x < minX) minX = x;
                if (y < minY) minY = y;
                if (x > maxX) maxX = x;
                if (y > maxY) maxY = y;
              }
            }
          }
        }

        ctx.putImageData(imgData, 0, 0);

        if (maxX > minX && maxY > minY) {
          const pad = 6;
          const cropX = Math.max(0, minX - pad);
          const cropY = Math.max(0, minY - pad);
          const cropW = Math.min(w - cropX, maxX - minX + pad * 2);
          const cropH = Math.min(h - cropY, maxY - minY + pad * 2);

          const outCanvas = document.createElement('canvas');
          outCanvas.width = cropW;
          outCanvas.height = cropH;
          const outCtx = outCanvas.getContext('2d');
          if (outCtx) {
            outCtx.drawImage(canvas, cropX, cropY, cropW, cropH, 0, 0, cropW, cropH);
            if (active) {
              setCleanDataUrl(outCanvas.toDataURL('image/png'));
            }
          }
        }
      } catch {
        // Fallback to raw src if canvas manipulation fails
      }
    };
    img.src = src;
    return () => {
      active = false;
    };
  }, [src]);

  return <img src={cleanDataUrl} alt="" className={className} />;
};

export type VisualStyleMode = 'render-3d' | 'cad-2d';

export interface GeneratedConceptItem {
  id: string;
  filename?: string;
  imageUrl: string;
  publicPath?: string;
  fullImageUrl?: string;
  base64Data: string;
  mimeType: string;
  visualStyle: VisualStyleMode;
  ideaPrompt: string;
  woodSpecies: string;
  stainFinish?: string;
  designStyle: string;
  addedDetails: string;
  summarySpec: string;
  modelEngine?: string;
  timestamp: string;
}

export interface UploadedRoomPhoto {
  name: string;
  mimeType: string;
  dataUrl: string;
  base64Data: string;
}

export interface ConceptVisualizerState {
  ideaPrompt: string;
  visualStyle: VisualStyleMode;
  woodSpecies: string;
  customWoodText: string;
  stainFinish: string;
  customFinishText: string;
  designStyle: string;
  customStyleText: string;
  addedDetails: string;
  customDetailsText: string;
  uploadedPhoto: UploadedRoomPhoto | null;
  history: GeneratedConceptItem[];
  activeConceptId: string | null;
}

interface ConceptVisualizerProps {
  placement: 'visualizer' | 'methodology' | 'inquire';
  state: ConceptVisualizerState;
  onChangeState: React.Dispatch<React.SetStateAction<ConceptVisualizerState>>;
  onSendToInquiry?: (concept: GeneratedConceptItem | null) => void;
  onApplyToInquiryForm?: (concept: GeneratedConceptItem) => void;
}

const WOOD_OPTIONS = [
  'American Black Walnut',
  'Rift White Oak',
  'Quarter-Sawn White Oak',
  'Hard White Maple',
  'American Cherry',
  'Natural White Ash',
  'Vertical-Grain Douglas Fir',
  'Natural Baltic Birch Plywood',
  'Matte HPL + Exposed Baltic Birch Ply',
  'Brushed Steel / Aluminum + Hardwood',
  'Honed Stone / Travertine + Hardwood',
  'Custom / Exotic Material',
];

const WOOD_SWATCH_META: Record<
  string,
  { color: string; hint: string; textureUrl?: string }
> = {
  'American Black Walnut': {
    color: '#4A3222',
    hint: 'Natural dark chocolate heartwood',
    textureUrl: '/assets/textures/american-black-walnut.jpg',
  },
  'Rift White Oak': {
    color: '#CBB89D',
    hint: 'Natural raw wheat-straw grain',
    textureUrl: '/assets/textures/rift-white-oak.jpg',
  },
  'Quarter-Sawn White Oak': {
    color: '#BFA582',
    hint: 'Natural medullary ray fleck',
    textureUrl: '/assets/textures/quarter-sawn-white-oak.jpg',
  },
  'Hard White Maple': {
    color: '#E8D8BE',
    hint: 'Natural creamy pale blonde',
    textureUrl: '/assets/textures/hard-white-maple.jpg',
  },
  'American Cherry': {
    color: '#A65E3E',
    hint: 'Natural warm amber heartwood',
    textureUrl: '/assets/textures/american-cherry.jpg',
  },
  'Natural White Ash': {
    color: '#DECBA8',
    hint: 'Natural blond cathedral grain',
    textureUrl: '/assets/textures/natural-white-ash.jpg',
  },
  'Vertical-Grain Douglas Fir': {
    color: '#C98C5B',
    hint: 'Natural straight amber grain',
    textureUrl: '/assets/textures/vertical-grain-douglas-fir.jpg',
  },
  'Natural Baltic Birch Plywood': {
    color: '#E2CFAF',
    hint: 'Natural birch + 13-ply edges',
    textureUrl: '/assets/textures/natural-baltic-birch-plywood.jpg',
  },
  'Matte HPL + Exposed Baltic Birch Ply': {
    color: '#E5E1D8',
    hint: 'Matte laminate + ply edges',
    textureUrl: '/assets/textures/matte-hpl-baltic-birch.jpg',
  },
  'Brushed Steel / Aluminum + Hardwood': {
    color: '#7A7F85',
    hint: 'Architectural metal + natural timber',
    textureUrl: '/assets/textures/brushed-steel-aluminum-hardwood.jpg',
  },
  'Honed Stone / Travertine + Hardwood': {
    color: '#D8D0C3',
    hint: 'Natural honed stone + timber',
    textureUrl: '/assets/textures/honed-stone-travertine-hardwood.jpg',
  },
  'Custom / Exotic Material': {
    color: '#EF6922',
    hint: 'Custom timber, metal or stone',
  },
};

/**
 * Complete Official Rubio Monocoat Oil Plus 2C 40-Color Palette + Studio Clear / Custom Finishes
 */
const RUBIO_FINISH_GROUPS: { group: string; options: string[] }[] = [
  {
    group: 'Rubio Monocoat Oil Plus 2C — Clear & Raw-Look',
    options: [
      'Rubio Monocoat — Pure',
      'Rubio Monocoat — Natural',
      'Rubio Monocoat — White 5%',
      'Rubio Monocoat — Mist 5%',
      'Rubio Monocoat — Smoke 5%',
    ],
  },
  {
    group: 'Rubio Monocoat Oil Plus 2C — Whites & Greys',
    options: [
      'Rubio Monocoat — Super White',
      'Rubio Monocoat — Cotton White',
      'Rubio Monocoat — White',
      'Rubio Monocoat — Vanilla',
      'Rubio Monocoat — Linen',
      'Rubio Monocoat — Almond',
      'Rubio Monocoat — Dunes',
      'Rubio Monocoat — Mist',
      'Rubio Monocoat — Oyster',
      'Rubio Monocoat — Shell Grey',
      'Rubio Monocoat — Ash Grey',
      'Rubio Monocoat — Smoke',
    ],
  },
  {
    group: 'Rubio Monocoat Oil Plus 2C — Warm & Medium Browns',
    options: [
      'Rubio Monocoat — Golden Hour',
      'Rubio Monocoat — Honey',
      'Rubio Monocoat — Dulce',
      'Rubio Monocoat — Light Roast',
      'Rubio Monocoat — Affogato',
      'Rubio Monocoat — Cortado',
      'Rubio Monocoat — Macchiato',
      'Rubio Monocoat — Hazelnut',
      'Rubio Monocoat — Bourbon',
      'Rubio Monocoat — Vienna',
    ],
  },
  {
    group: 'Rubio Monocoat Oil Plus 2C — Dark Browns & Blacks',
    options: [
      'Rubio Monocoat — Castle Brown',
      'Rubio Monocoat — Walnut',
      'Rubio Monocoat — Dark Oak',
      'Rubio Monocoat — Cocoa',
      'Rubio Monocoat — Mocha',
      'Rubio Monocoat — Chocolate',
      'Rubio Monocoat — Arabica',
      'Rubio Monocoat — Dark Roast',
      'Rubio Monocoat — Charcoal',
      'Rubio Monocoat — Black',
    ],
  },
  {
    group: 'Rubio Monocoat Oil Plus 2C — Architectural Accents',
    options: [
      'Rubio Monocoat — Fern',
      'Rubio Monocoat — Midnight Sky',
      'Rubio Monocoat — Red Velvet',
    ],
  },
  {
    group: 'Other Studio Finishes',
    options: [
      'Raw Unfinished (Sanded Natural)',
      'Clear Waterborne Matte Poly (Dead-Flat)',
      'Custom Rubio Mix / Stain Finish',
    ],
  },
];

const RUBIO_FINISH_META: Record<string, { color: string; hint: string }> = {
  'Rubio Monocoat — Pure': { color: '#D2B589', hint: 'Clear unpigmented matte oil' },
  'Rubio Monocoat — Natural': { color: '#DFC9A6', hint: 'Raw unfinished-wood look' },
  'Rubio Monocoat — White 5%': { color: '#E3D3B8', hint: 'Subtle Nordic wash' },
  'Rubio Monocoat — Mist 5%': { color: '#DDD3C3', hint: 'Soft pale misty tint' },
  'Rubio Monocoat — Smoke 5%': { color: '#CFC4B4', hint: 'Hint of cool smoked taupe' },
  'Rubio Monocoat — Super White': { color: '#F3EFE8', hint: 'Bright opaque Scandinavian white' },
  'Rubio Monocoat — Cotton White': { color: '#ECE5D8', hint: 'Soft warm matte white' },
  'Rubio Monocoat — White': { color: '#EAE1D2', hint: 'Classic whitewashed grain' },
  'Rubio Monocoat — Vanilla': { color: '#E8D8BC', hint: 'Warm creamy ivory wash' },
  'Rubio Monocoat — Linen': { color: '#DCCDB4', hint: 'Light woven flax neutral' },
  'Rubio Monocoat — Almond': { color: '#D4BE9B', hint: 'Warm pale almond tone' },
  'Rubio Monocoat — Dunes': { color: '#CBB89D', hint: 'Warm coastal sand beige' },
  'Rubio Monocoat — Mist': { color: '#C7BFB2', hint: 'Soft pale architectural grey' },
  'Rubio Monocoat — Oyster': { color: '#BDB3A3', hint: 'Muted warm greige' },
  'Rubio Monocoat — Shell Grey': { color: '#A9A297', hint: 'Clean neutral silver-grey' },
  'Rubio Monocoat — Ash Grey': { color: '#8F8A82', hint: 'Cool architectural ash grey' },
  'Rubio Monocoat — Smoke': { color: '#7D7468', hint: 'Weathered fumed taupe-grey' },
  'Rubio Monocoat — Golden Hour': { color: '#C99B57', hint: 'Warm sunlit golden amber' },
  'Rubio Monocoat — Honey': { color: '#BC8A47', hint: 'Classic warm honey gold' },
  'Rubio Monocoat — Dulce': { color: '#B58453', hint: 'Warm caramel-tan' },
  'Rubio Monocoat — Light Roast': { color: '#A67C52', hint: 'Toasted light coffee brown' },
  'Rubio Monocoat — Affogato': { color: '#9D7755', hint: 'Creamy warm medium brown' },
  'Rubio Monocoat — Cortado': { color: '#916B4B', hint: 'Balanced neutral café brown' },
  'Rubio Monocoat — Macchiato': { color: '#876447', hint: 'Rich medium roasted brown' },
  'Rubio Monocoat — Hazelnut': { color: '#825B3B', hint: 'Warm nutty chestnut brown' },
  'Rubio Monocoat — Bourbon': { color: '#7A4E2D', hint: 'Deep toasted amber-brown' },
  'Rubio Monocoat — Vienna': { color: '#74513A', hint: 'Classic European warm brown' },
  'Rubio Monocoat — Castle Brown': { color: '#63442E', hint: 'Timeless dark heritage brown' },
  'Rubio Monocoat — Walnut': { color: '#5A3D2B', hint: 'Rich dark walnut tone' },
  'Rubio Monocoat — Dark Oak': { color: '#4E392B', hint: 'Deep smoked-oak umber' },
  'Rubio Monocoat — Cocoa': { color: '#543A2C', hint: 'Warm dark cocoa brown' },
  'Rubio Monocoat — Mocha': { color: '#4A3429', hint: 'Deep roasted mocha brown' },
  'Rubio Monocoat — Chocolate': { color: '#412C22', hint: 'Rich dark chocolate brown' },
  'Rubio Monocoat — Arabica': { color: '#3A2820', hint: 'Deep espresso coffee bean' },
  'Rubio Monocoat — Dark Roast': { color: '#31231D', hint: 'Near-black dark espresso' },
  'Rubio Monocoat — Charcoal': { color: '#2B2B2B', hint: 'Deep architectural charcoal' },
  'Rubio Monocoat — Black': { color: '#171717', hint: 'Jet-black ebonized open grain' },
  'Rubio Monocoat — Fern': { color: '#4F5D4E', hint: 'Muted architectural forest green' },
  'Rubio Monocoat — Midnight Sky': { color: '#2D3A4B', hint: 'Deep slate-indigo blue' },
  'Rubio Monocoat — Red Velvet': { color: '#6B2D2C', hint: 'Deep oxblood-burgundy oil' },
  'Raw Unfinished (Sanded Natural)': { color: '#E2D2B8', hint: 'Unsealed freshly sanded wood' },
  'Clear Waterborne Matte Poly (Dead-Flat)': { color: '#D9C6A5', hint: 'Zero-sheen protective clear' },
  'Custom Rubio Mix / Stain Finish': { color: '#EF6922', hint: 'Custom blend or studio finish' },
};

const DESIGN_STYLE_OPTIONS = [
  'Architectural Minimalist',
  'Mid-Century Modern',
  'Japandi / Wabi-Sabi',
  'Scandinavian Craft',
  'Sculptural & Radiused',
  'Shaker / Neo-Traditional',
  'Warm Brutalist / Monolithic',
  'Modular & Structural',
  'Modernist / International',
  'Industrial Architectural',
  'Craftsman / Arts & Crafts',
  'Contemporary Luxury',
  'Organic Modern',
  'Custom Direction',
];

const ADDED_DETAILS_GROUPS: { group: string; options: string[] }[] = [
  {
    group: 'Doors & Access',
    options: [
      'Curved Sliding Tambour',
      'Retracting Pocket Doors',
      'Flush Inset Frame',
      'Full-Overlay Slab Doors',
      'Shaker Rail & Stile',
      'Sliding Bypass / Shoji Doors',
      'Fluted / Reeded Glass Fronts',
      'Woven Cane / Perforated Metal Inserts',
      'Drop-Front / Lift-Up Doors',
      'Open Architectural Shelving',
    ],
  },
  {
    group: 'Texture & Joinery',
    options: [
      'Deep Fluted / Reeded Faces',
      'Continuous Bookmatched Grain',
      '45° Waterfall Miters',
      'Exposed Dovetail Drawers',
      'Exposed Box Finger-Joints',
      'Through-Tenon / Wedged Joinery',
      'Slatted / Louvered Wood Panels',
      'Scalloped / Carved Relief',
      'Soft Radiused / Bullnose Edges',
      'Shadow-Line Negative Reveals',
    ],
  },
  {
    group: 'Hardware & Lighting',
    options: [
      'Integrated Finger-Pull Routing',
      'Handleless Push-to-Open',
      'Turned Hardwood Pulls',
      'Unlacquered Brass Hardware',
      'Matte Black Architectural Pulls',
      'Brushed Stainless / Nickel Pulls',
      'Recessed 2700K LED Strip Lighting',
      'Warm Interior Display Puck Lights',
      'Concealed Soft-Close Undermounts',
      'Custom Detail',
    ],
  },
];

/**
 * 6 Signature Casegoods Project Concept Templates
 */
const QUICK_IDEA_PRESETS = [
  {
    label: '01 / SCULPTURAL WET BAR',
    prompt:
      'A curved, freestanding wet bar island with wraparound fluted tambour paneling, a cantilevered solid-wood bartop, hidden bottle storage, and an unlacquered brass bar rail.',
    wood: 'Rift White Oak',
    finish: 'Rubio Monocoat — Pure',
    style: 'Sculptural & Radiused',
    details: 'Curved Sliding Tambour + Unlacquered Brass Hardware + Recessed 2700K LED Strip Lighting',
  },
  {
    label: '02 / MODULAR MORTISE WALL',
    prompt:
      'A floor-to-ceiling architectural peg-and-mortise hardwood wall system with reconfigurable cantilevered shelves, a drop-down writing desk, hidden cable channels, and suspended credenza modules.',
    wood: 'Hard White Maple',
    finish: 'Rubio Monocoat — Natural',
    style: 'Modular & Structural',
    details: 'Open Architectural Shelving + Exposed Box Finger-Joints + Shadow-Line Negative Reveals',
  },
  {
    label: '03 / HI-FI LISTENING CONSOLE',
    prompt:
      'A statement audiophile credenza engineered for a turntable, tube amp, and vinyl archive—featuring deep-fluted solid walnut doors, acoustic slatted speaker bays, exposed box-jointed corners, and lathe-turned hardwood pulls.',
    wood: 'American Black Walnut',
    finish: 'Rubio Monocoat — Pure',
    style: 'Mid-Century Modern',
    details:
      'Deep Fluted / Reeded Faces + Slatted / Louvered Wood Panels + Turned Hardwood Pulls',
  },
  {
    label: '04 / HIDDEN-FUNCTION BUILT-IN',
    prompt:
      'A full-wall architectural built-in wrapping an awkward alcove—combining a deep window bench, retracting pocket doors that conceal a full home bar or workspace, and asymmetrical display cubbies.',
    wood: 'Natural White Ash',
    finish: 'Rubio Monocoat — Black',
    style: 'Architectural Minimalist',
    details:
      'Retracting Pocket Doors + Recessed 2700K LED Strip Lighting + Handleless Push-to-Open',
  },
  {
    label: '05 / HEIRLOOM DINING TABLE',
    prompt:
      'An architectural 10-foot dining table crafted from thick bookmatched planks with exposed wedged through-tenon trestle legs, soft bullnose edge profiling, and a hand-rubbed matte oil finish.',
    wood: 'Quarter-Sawn White Oak',
    finish: 'Rubio Monocoat — White 5%',
    style: 'Japandi / Wabi-Sabi',
    details:
      'Continuous Bookmatched Grain + Through-Tenon / Wedged Joinery + Soft Radiused / Bullnose Edges',
  },
  {
    label: '06 / ARCHITECTURAL KITCHEN ISLAND',
    prompt:
      'A monolithic chef kitchen island pairing a honed travertine waterfall counter over warm dark-oiled white oak cabinetry, flush inset drawers with exposed dovetails, and unlacquered brass pulls.',
    wood: 'Rift White Oak',
    finish: 'Rubio Monocoat — Dark Oak',
    style: 'Contemporary Luxury',
    details:
      'Flush Inset Frame + Exposed Dovetail Drawers + Unlacquered Brass Hardware',
  },
];

interface ServerLoggedConcept {
  id: string;
  filename: string;
  publicPath: string;
  fullImageUrl: string;
  visualStyle: 'render-3d' | 'cad-2d';
  ideaPrompt: string;
  woodSpecies: string;
  designStyle: string;
  addedDetails?: string;
  summarySpec: string;
  createdAt: string;
}

export const ConceptVisualizer: React.FC<ConceptVisualizerProps> = ({
  placement,
  state,
  onChangeState,
  onSendToInquiry,
  onApplyToInquiryForm,
}) => {
  const [isGenerating, setIsGenerating] = useState(false);
  const [refinementText, setRefinementText] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [fullscreenConcept, setFullscreenConcept] = useState<GeneratedConceptItem | null>(null);
  const [syncedNotice, setSyncedNotice] = useState(false);
  const [showArchiveModal, setShowArchiveModal] = useState(false);
  const [archiveList, setArchiveList] = useState<ServerLoggedConcept[]>([]);
  const [loadingArchive, setLoadingArchive] = useState(false);

  const { user, getFreshToken, signInWithGoogle, signOutUser } = useAuth();
  const photoInputRef = useRef<HTMLInputElement | null>(null);

  const OWNER_PHONE = '+14028308782';
  const OWNER_PHONE_DISPLAY = '402-830-8782';
  const OWNER_EMAIL = 'josh@casegoodsomaha.com';

  const activeConcept =
    state.history.find((item) => item.id === state.activeConceptId) ||
    state.history[0] ||
    null;

  const resolvedWoodSpecies =
    state.woodSpecies === 'Custom / Exotic Material'
      ? state.customWoodText.trim() || 'Exotic Hardwood'
      : state.woodSpecies;

  const resolvedStainFinish =
    state.stainFinish === 'Custom Rubio Mix / Stain Finish'
      ? state.customFinishText.trim() || 'Custom Rubio Monocoat Oil Finish'
      : state.stainFinish || 'Rubio Monocoat — Pure';

  const selectedDetailsList = state.addedDetails
    .split(/\s*\+\s*/)
    .map((d) => d.trim())
    .filter(Boolean);

  const hasCustomDetailSelected = selectedDetailsList.includes('Custom Detail');

  const toggleAddedDetail = (detailOpt: string) => {
    onChangeState((prev) => {
      const current = prev.addedDetails
        .split(/\s*\+\s*/)
        .map((d) => d.trim())
        .filter(Boolean);

      if (current.includes(detailOpt)) {
        const next = current.filter((d) => d !== detailOpt);
        return {
          ...prev,
          addedDetails: next.join(' + '),
        };
      }

      const next = [...current, detailOpt];

      return {
        ...prev,
        addedDetails: next.join(' + '),
      };
    });
  };

  const resolvedDesignStyle =
    state.designStyle === 'Custom Direction'
      ? state.customStyleText.trim() || 'Custom Studio Direction'
      : state.designStyle;

  const resolvedAddedDetails =
    selectedDetailsList
      .map((d) =>
        d === 'Custom Detail' ? state.customDetailsText.trim() || 'Custom Millwork Detail' : d
      )
      .filter(Boolean)
      .join(' + ') || 'Clean Architectural Millwork';

  const hasSettingsChanged = Boolean(
    activeConcept &&
      (activeConcept.woodSpecies !== resolvedWoodSpecies ||
        (activeConcept.stainFinish || 'Rubio Monocoat — Pure') !== resolvedStainFinish ||
        activeConcept.designStyle !== resolvedDesignStyle ||
        activeConcept.addedDetails !== resolvedAddedDetails ||
        activeConcept.visualStyle !== state.visualStyle)
  );

  const isStudioOwner = Boolean(
    user?.email && user.email.toLowerCase() === 'jmheinke1@gmail.com'
  );

  const fetchServerArchive = async () => {
    setLoadingArchive(true);
    try {
      const token = await getFreshToken();
      const headers: Record<string, string> = {};
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
      const res = await fetch('/api/generated-concepts', { headers });
      if (res.ok) {
        const data = await res.json();
        setArchiveList(Array.isArray(data.concepts) ? data.concepts : []);
      }
    } catch {
      // Ignore background archive fetch errors
    } finally {
      setLoadingArchive(false);
    }
  };

  useEffect(() => {
    if (showArchiveModal) {
      fetchServerArchive();
    }
  }, [showArchiveModal]);

  const parseDataUrl = (dataUrl: string): { mimeType: string; base64Data: string } => {
    const match = dataUrl.match(/^data:([^;]+);base64,(.+)$/);
    if (!match) {
      return { mimeType: 'image/png', base64Data: '' };
    }
    return { mimeType: match[1], base64Data: match[2] };
  };

  const handlePhotoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const reader = new FileReader();
    reader.onload = () => {
      const rawDataUrl = typeof reader.result === 'string' ? reader.result : '';
      if (!rawDataUrl) return;

      const applyPhoto = (dataUrl: string, fallbackMime: string) => {
        const { mimeType, base64Data } = parseDataUrl(dataUrl);
        if (base64Data) {
          onChangeState((prev) => ({
            ...prev,
            uploadedPhoto: {
              name: file.name,
              mimeType: mimeType || fallbackMime,
              dataUrl,
              base64Data,
            },
          }));
        }
      };

      // Downscale very large phone photos (>1600px) so room-photo uploads stay fast & under Gemini's inline limit
      const img = new Image();
      img.onload = () => {
        const MAX_DIM = 1600;
        let targetW = img.naturalWidth || 1200;
        let targetH = img.naturalHeight || 900;

        if (targetW > MAX_DIM || targetH > MAX_DIM) {
          const ratio = Math.min(MAX_DIM / targetW, MAX_DIM / targetH);
          targetW = Math.round(targetW * ratio);
          targetH = Math.round(targetH * ratio);
        }

        const canvas = document.createElement('canvas');
        canvas.width = targetW;
        canvas.height = targetH;
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.drawImage(img, 0, 0, targetW, targetH);
          const outputMime = file.type === 'image/png' ? 'image/png' : 'image/jpeg';
          const compressedUrl =
            outputMime === 'image/png'
              ? canvas.toDataURL('image/png')
              : canvas.toDataURL('image/jpeg', 0.88);
          applyPhoto(compressedUrl, outputMime);
          return;
        }
        applyPhoto(rawDataUrl, file.type || 'image/jpeg');
      };
      img.onerror = () => applyPhoto(rawDataUrl, file.type || 'image/jpeg');
      img.src = rawDataUrl;
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const handleClearPhoto = () => {
    onChangeState((prev) => ({ ...prev, uploadedPhoto: null }));
  };

  const runGeneration = async (mode: 'new' | 'refine', overrideStyle?: VisualStyleMode) => {
    const targetStyle = overrideStyle ?? state.visualStyle;
    const promptToUse = state.ideaPrompt.trim();

    if (!promptToUse && mode === 'new') {
      setErrorMsg('Please describe your custom furniture or built-in idea first.');
      return;
    }

    if (
      state.woodSpecies === 'Custom / Exotic Material' &&
      !state.customWoodText.trim() &&
      mode === 'new'
    ) {
      setErrorMsg('Please enter the custom timber, metal, or material you have in mind.');
      return;
    }

    if (hasCustomDetailSelected && !state.customDetailsText.trim() && mode === 'new') {
      setErrorMsg('Please enter the custom cabinetry or furniture detail you have in mind.');
      return;
    }

    if (mode === 'refine' && !refinementText.trim() && !overrideStyle && !hasSettingsChanged) {
      setErrorMsg(
        'Change a timber, style, or detail setting above — or enter a refinement note first.'
      );
      return;
    }

    setErrorMsg(null);
    setIsGenerating(true);

    try {
      let sourceImage: { data: string; mimeType: string } | null = null;
      let sourceImageMode: 'room-photo' | 'refine-concept' = 'room-photo';

      if (mode === 'refine' && activeConcept) {
        sourceImage = {
          data: activeConcept.base64Data,
          mimeType: activeConcept.mimeType,
        };
        sourceImageMode = 'refine-concept';
      } else if (state.uploadedPhoto) {
        sourceImage = {
          data: state.uploadedPhoto.base64Data,
          mimeType: state.uploadedPhoto.mimeType,
        };
        sourceImageMode = 'room-photo';
      }

      const token = await getFreshToken();
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }

      const previousSpecs =
        mode === 'refine' && activeConcept
          ? {
              visualStyle: activeConcept.visualStyle,
              woodSpecies: activeConcept.woodSpecies,
              stainFinish: activeConcept.stainFinish || 'Rubio Monocoat — Pure',
              designStyle: activeConcept.designStyle,
              addedDetails: activeConcept.addedDetails,
            }
          : null;

      const effectiveRefinementPrompt =
        mode === 'refine'
          ? refinementText.trim() ||
            (overrideStyle === 'cad-2d'
              ? 'Convert this exact design into a dimensioned 2D Rhino CAD elevation shop drawing'
              : overrideStyle === 'render-3d'
              ? 'Render this exact design as a photorealistic 3D studio hardwood proposal'
              : 'Update this exact piece to match the newly selected timber, style, and cabinetry details while keeping its core layout and proportions')
          : '';

      const response = await fetch('/api/visualize-concept', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          ideaPrompt: promptToUse || activeConcept?.ideaPrompt || 'Custom wood project',
          visualStyle: targetStyle,
          woodSpecies: resolvedWoodSpecies,
          stainFinish: resolvedStainFinish,
          designStyle: resolvedDesignStyle,
          addedDetails: resolvedAddedDetails,
          refinementPrompt: effectiveRefinementPrompt,
          sourceImage,
          sourceImageMode,
          previousSpecs,
        }),
      });

      const data = await response.json();
      if (!response.ok || data.error) {
        throw new Error(data.error || 'Failed to generate concept preview.');
      }

      const { mimeType, base64Data } = parseDataUrl(data.imageUrl);
      const conceptId = data.id || `concept-${Date.now()}`;
      const newConcept: GeneratedConceptItem = {
        id: conceptId,
        filename: data.filename,
        imageUrl: data.imageUrl,
        publicPath: data.publicPath,
        fullImageUrl: data.fullImageUrl || `${window.location.origin}${data.publicPath || ''}`,
        base64Data,
        mimeType,
        visualStyle: targetStyle,
        ideaPrompt: promptToUse || activeConcept?.ideaPrompt || '',
        woodSpecies: resolvedWoodSpecies,
        stainFinish: resolvedStainFinish,
        designStyle: resolvedDesignStyle,
        addedDetails: resolvedAddedDetails,
        summarySpec: data.summarySpec,
        modelEngine: data.modelEngine,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };

      // Automatically render the watermarked Casegoods sheet and save it back to the server file
      if (data.filename) {
        renderWatermarkedSheet({
          imageSrc: data.imageUrl,
          projectHeader: `${conceptId.toUpperCase()} — ${resolvedWoodSpecies}`,
          drawingTypeLabel:
            targetStyle === 'cad-2d' ? '2D CAD ELEVATION SKETCH' : '3D HARDWOOD RENDERING',
          bottomSpecLine: `${resolvedWoodSpecies} · ${resolvedDesignStyle} · ${resolvedAddedDetails}`,
          leftBoxFill: '#EF6922',
          leftBoxText: '#000000',
          rightBoxFill: targetStyle === 'cad-2d' ? '#FDCB33' : '#27AAE0',
          rightBoxText: '#000000',
        })
          .then(({ dataUrl: watermarkedDataUrl }) => {
            fetch('/api/save-watermarked-concept', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                filename: data.filename,
                watermarkedDataUrl,
              }),
            }).catch(() => {});
          })
          .catch(() => {});
      }

      onChangeState((prev) => ({
        ...prev,
        visualStyle: targetStyle,
        history: [newConcept, ...prev.history],
        activeConceptId: newConcept.id,
      }));

      if (mode === 'refine') {
        setRefinementText('');
      }

      if (onApplyToInquiryForm) {
        onApplyToInquiryForm(newConcept);
      }
    } catch (err: unknown) {
      const msg =
        err instanceof Error
          ? err.message
          : 'Unable to generate visualization right now. Please try again.';
      setErrorMsg(msg);
    } finally {
      setIsGenerating(false);
    }
  };

  /**
   * Reliable Watermarked PNG Download:
   * Composites the full Casegoods architectural sheet frame (1.5px outer border,
   * top-left project name/number box, top-center Casegoods logo, top-right
   * drawing/rendering box, and inner 1px stage frame) onto the saved PNG.
   */
  const handleDownloadConcept = async (concept: GeneratedConceptItem) => {
    const styleSlug = concept.visualStyle === 'cad-2d' ? '2d-cad' : '3d-proposal';
    const downloadFileName = `casegoods-concept-${styleSlug}-${Date.now()}.png`;

    try {
      await downloadWatermarkedSheet(
        {
          imageSrc: concept.imageUrl || concept.publicPath || '',
          projectHeader: `${concept.id.toUpperCase()} — ${concept.woodSpecies}`,
          drawingTypeLabel:
            concept.visualStyle === 'cad-2d'
              ? '2D CAD ELEVATION SKETCH'
              : '3D HARDWOOD RENDERING',
          bottomSpecLine: `${concept.woodSpecies} · ${concept.designStyle} · ${concept.addedDetails}`,
          leftBoxFill: '#EF6922',
          leftBoxText: '#000000',
          rightBoxFill: concept.visualStyle === 'cad-2d' ? '#FDCB33' : '#27AAE0',
          rightBoxText: '#000000',
        },
        downloadFileName
      );
      return;
    } catch {
      // Fallback to server attachment endpoint if canvas conversion fails
    }

    const serverFile =
      concept.filename ||
      (concept.publicPath ? concept.publicPath.split('/').pop() : '');
    if (serverFile) {
      const link = document.createElement('a');
      link.href = `/api/download-concept/${encodeURIComponent(serverFile)}`;
      link.download = downloadFileName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    }
  };

  const handleDirectSendToJosh = (concept: GeneratedConceptItem, channel: 'sms' | 'email') => {
    const imageLink = concept.fullImageUrl || `${window.location.origin}${concept.publicPath || ''}`;
    const bodyText = `CASEGOODS CUSTOM CONCEPT GENERATED
Idea: ${concept.ideaPrompt}
Primary Timber: ${concept.woodSpecies}
Design Style: ${concept.designStyle}
Added Details: ${concept.addedDetails}
Format: ${concept.visualStyle === 'cad-2d' ? '2D CAD Elevation Sketch' : '3D Hardwood Render'}
Concept Image Link: ${imageLink}`;

    if (channel === 'sms') {
      window.location.href = `sms:${OWNER_PHONE}?&body=${encodeURIComponent(bodyText)}`;
    } else {
      const subject = `Custom Concept Generated: ${concept.woodSpecies} (${concept.designStyle})`;
      window.location.href = `mailto:${OWNER_EMAIL}?subject=${encodeURIComponent(
        subject
      )}&body=${encodeURIComponent(bodyText)}`;
    }
  };

  const headerBarBg = 'bg-black text-white';

  return (
    <div>
      {/* Unified Main Framed Concept Studio Container with Incorporated Drafting Black Header */}
      <div className="w-full bg-white border-[1.5px] border-black rounded-[9px] overflow-hidden">
        {/* Incorporated Section Title Block Bar — Drafting Black (#000000) + White Ink */}
        <div
          className={`w-full ${headerBarBg} border-b-[1.5px] border-black px-5 py-3 flex flex-wrap items-center justify-between gap-2 select-none`}
        >
          <span className="text-[0.80rem] sm:text-[0.86rem] tracking-cad capitalize font-bold">
            06 / Custom Concept Visualizer — Test Your Custom Build Idea In 3D Render Or 2D CAD
          </span>
          <div className="flex flex-wrap items-center gap-2 sm:gap-3">
            <span className="hidden sm:inline text-[0.70rem] tracking-cad capitalize font-medium text-[#FDCB33]">
              DWG-CG-006
            </span>
            {user ? (
              <button
                type="button"
                onClick={() => signOutUser()}
                className="bg-white text-black hover:bg-[#FDCB33] hover:text-black border border-black rounded-[9px] px-3 py-1 text-[0.66rem] tracking-cad capitalize font-medium transition-colors cursor-pointer"
                title="Sign out of your account"
              >
                {user.displayName || user.email || 'Signed In'} · Sign Out
              </button>
            ) : (
              <button
                type="button"
                onClick={() => signInWithGoogle()}
                className="bg-[#FDCB33] hover:bg-white text-black border border-black rounded-[9px] px-3 py-1 text-[0.66rem] tracking-cad capitalize font-medium transition-colors cursor-pointer"
                title="Sign in with Google to link your saved concepts to your account"
              >
                Google Sign In
              </button>
            )}
            {isStudioOwner && (
              <button
                type="button"
                onClick={() => setShowArchiveModal(true)}
                className="bg-white hover:bg-[#FDCB33] text-black border border-black rounded-[9px] px-3 py-1 text-[0.66rem] tracking-cad capitalize font-medium transition-colors cursor-pointer inline-flex items-center gap-1.5"
                title="View all customer concepts generated through this visualizer"
              >
                <FolderOpen className="w-3.5 h-3.5" />
                <span>Studio Concept Log</span>
              </button>
            )}
          </div>
        </div>

        {/* Inner Sheet Body */}
        <div className="p-5 sm:p-7 space-y-6">
          {/* Top Row: Lead Instructions + Output Style Switcher (3D Realistic Rendering vs 2D Elevation Sketch) */}
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-black/20 pb-5">
            <div className="text-left space-y-1">
              <p className="text-[0.72rem] tracking-cad capitalize font-medium text-black">
                Describe A Piece Or Upload A Room Photo / Hand Sketch
              </p>
              <p className="text-[0.90rem] font-light text-black max-w-[68ch]">
                Sketch out a custom piece in 3D or 2D CAD—choose a studio template or write your
                own idea, pick your primary timber, direction, and joinery details, or upload a
                photo of your room to see it in place.
              </p>
            </div>

            {/* Visual Representation Mode Toggle */}
            <div
              className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 shrink-0"
              role="group"
              aria-label="Visual Output Style"
            >
              <button
                type="button"
                onClick={() =>
                  onChangeState((prev) => ({ ...prev, visualStyle: 'render-3d' }))
                }
                className={`py-2.5 px-4 rounded-[9px] border border-black text-[0.72rem] tracking-cad capitalize transition-colors cursor-pointer flex items-center justify-center gap-2.5 whitespace-nowrap ${
                  state.visualStyle === 'render-3d'
                    ? 'bg-[#EF6922] text-black font-medium'
                    : 'bg-white text-black hover:bg-[#CBCBCB] font-normal'
                }`}
              >
                <ProcessedCubeIcon
                  src="/assets/aistudio/IMG_4823_b2889f31.JPG"
                  className="w-4 h-4 object-contain shrink-0"
                />
                <span>3D Realistic Rendering</span>
              </button>

              <button
                type="button"
                onClick={() =>
                  onChangeState((prev) => ({ ...prev, visualStyle: 'cad-2d' }))
                }
                className={`py-2.5 px-4 rounded-[9px] border border-black text-[0.72rem] tracking-cad capitalize transition-colors cursor-pointer flex items-center justify-center gap-2.5 whitespace-nowrap ${
                  state.visualStyle === 'cad-2d'
                    ? 'bg-[#FDCB33] text-black font-medium'
                    : 'bg-white text-black hover:bg-[#CBCBCB] font-normal'
                }`}
              >
                <img
                  src="/assets/aistudio/Asset-1_70446043.png"
                  alt=""
                  className="w-4 h-4 object-contain shrink-0"
                />
                <span>2D Elevation Sketch</span>
              </button>
            </div>
          </div>

          {/* Full-Width Customization Workbench + Full-Width Concept Preview Stage Below */}
          <div className="w-full space-y-5 text-left">
            {/* Row 1: 6 Signature Quick Concept Templates (Full-Width 3-Column Strip) */}
            <div className="space-y-2">
              <span className="block text-[0.68rem] tracking-cad capitalize font-medium text-black">
                QUICK CONCEPT TEMPLATES (6 SIGNATURE STARTING IDEAS):
              </span>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {QUICK_IDEA_PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() =>
                      onChangeState((prev) => ({
                        ...prev,
                        ideaPrompt: preset.prompt,
                        woodSpecies: preset.wood,
                        stainFinish: preset.finish,
                        designStyle: preset.style,
                        addedDetails: preset.details,
                      }))
                    }
                    className="py-2.5 px-3.5 rounded-[9px] border border-black bg-white hover:bg-[#EF6922] text-black text-[0.70rem] tracking-cad capitalize font-medium text-left transition-colors cursor-pointer truncate"
                  >
                    {preset.label}
                  </button>
                ))}
              </div>
            </div>

            {/* Row 2: 01 / Custom Idea Prompt Input (Unified Flush-Header Card) */}
            <div className="border border-black rounded-[9px] bg-white overflow-hidden flex flex-col">
              <label
                htmlFor={`visualizer-prompt-${placement}`}
                className="block bg-[#CBCBCB] text-black border-b border-black py-2 px-3.5 text-[0.70rem] tracking-cad capitalize font-bold cursor-pointer"
              >
                01 / Describe Your Custom Piece, Built-In Or Dimensions *
              </label>
              <textarea
                id={`visualizer-prompt-${placement}`}
                rows={3}
                value={state.ideaPrompt}
                onChange={(e) =>
                  onChangeState((prev) => ({ ...prev, ideaPrompt: e.target.value }))
                }
                placeholder="Describe what you want to build (e.g., a dining table, built-in bookcase, media console, desk, or custom bar)..."
                className="w-full bg-white text-black text-[0.90rem] p-3.5 font-light focus:outline-none focus:bg-[#FDCB33]/10 placeholder:text-black/45 leading-relaxed resize-y"
              />
            </div>

            {/* Row 3: 3-Column Studio Selectors (02 Primary Material · 03 Rubio Monocoat Stain & Finish · 04 Architectural Direction) */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
              {/* 02 / PRIMARY MATERIAL (NATURAL) */}
              <div className="border border-black rounded-[9px] bg-white overflow-hidden flex flex-col">
                <label
                  htmlFor={`visualizer-wood-${placement}`}
                  className="flex items-center justify-between gap-2 bg-[#27AAE0] text-black border-b border-black py-2 px-3.5 text-[0.70rem] tracking-cad capitalize font-bold cursor-pointer"
                >
                  <span>02 / Primary Material (Natural)</span>
                  {WOOD_SWATCH_META[state.woodSpecies] && (
                    <span className="inline-flex items-center gap-1.5 text-[0.60rem] tracking-normal normal-case font-medium bg-white/95 px-2 py-0.5 rounded-[5px] border border-black truncate max-w-[170px]">
                      {WOOD_SWATCH_META[state.woodSpecies].textureUrl ? (
                        <img
                          src={WOOD_SWATCH_META[state.woodSpecies].textureUrl}
                          alt=""
                          className="w-3.5 h-3.5 rounded-[3px] border border-black object-cover shrink-0"
                          referrerPolicy="no-referrer"
                        />
                      ) : (
                        <span
                          className="w-2.5 h-2.5 rounded-full border border-black shrink-0"
                          style={{ backgroundColor: WOOD_SWATCH_META[state.woodSpecies].color }}
                        />
                      )}
                      <span className="truncate">{WOOD_SWATCH_META[state.woodSpecies].hint}</span>
                    </span>
                  )}
                </label>

                <div className="flex items-stretch">
                  {WOOD_SWATCH_META[state.woodSpecies]?.textureUrl && (
                    <div
                      className="w-[46px] h-[44px] border-r border-black shrink-0 overflow-hidden bg-white"
                      title={`Natural studio material swatch: ${state.woodSpecies}`}
                    >
                      <img
                        src={WOOD_SWATCH_META[state.woodSpecies].textureUrl}
                        alt={`${state.woodSpecies} natural studio texture swatch`}
                        className="w-full h-full object-cover select-none"
                        referrerPolicy="no-referrer"
                      />
                    </div>
                  )}
                  <select
                    id={`visualizer-wood-${placement}`}
                    value={state.woodSpecies}
                    onChange={(e) =>
                      onChangeState((prev) => ({ ...prev, woodSpecies: e.target.value }))
                    }
                    className="w-full h-[44px] bg-white text-black text-[0.86rem] px-3 font-normal focus:outline-none cursor-pointer"
                  >
                    {WOOD_OPTIONS.map((wood) => (
                      <option key={wood} value={wood}>
                        {wood === 'Custom / Exotic Material'
                          ? 'Custom / Exotic Material (Enter Own Text)'
                          : wood}
                      </option>
                    ))}
                  </select>
                </div>

                {state.woodSpecies === 'Custom / Exotic Material' && (
                  <input
                    type="text"
                    value={state.customWoodText}
                    onChange={(e) =>
                      onChangeState((prev) => ({ ...prev, customWoodText: e.target.value }))
                    }
                    placeholder="Enter custom timber, metal, stone, or finish..."
                    className="w-full h-[42px] bg-white text-black text-[0.86rem] px-3.5 border-t border-black/20 font-light focus:outline-none focus:bg-[#27AAE0]/10 placeholder:text-black/45"
                  />
                )}
              </div>

              {/* 03 / RUBIO MONOCOAT STAIN & FINISH */}
              <div className="border border-black rounded-[9px] bg-white overflow-hidden flex flex-col">
                <label
                  htmlFor={`visualizer-finish-${placement}`}
                  className="flex items-center justify-between gap-2 bg-[#CBCBCB] text-black border-b border-black py-2 px-3.5 text-[0.70rem] tracking-cad capitalize font-bold cursor-pointer"
                >
                  <span>03 / Stain &amp; Finish (Rubio)</span>
                  {RUBIO_FINISH_META[state.stainFinish] && (
                    <span className="inline-flex items-center gap-1.5 text-[0.60rem] tracking-normal normal-case font-medium bg-white/95 px-2 py-0.5 rounded-[5px] border border-black truncate max-w-[165px]">
                      <span
                        className="w-3 h-3 rounded-[3px] border border-black shrink-0"
                        style={{ backgroundColor: RUBIO_FINISH_META[state.stainFinish].color }}
                      />
                      <span className="truncate">{RUBIO_FINISH_META[state.stainFinish].hint}</span>
                    </span>
                  )}
                </label>

                <div className="flex items-stretch">
                  <div
                    className="w-[46px] h-[44px] border-r border-black shrink-0 flex items-center justify-center bg-white"
                    title={`Rubio Monocoat Oil Plus 2C color chip: ${state.stainFinish}`}
                  >
                    <span
                      className="w-7 h-7 rounded-[5px] border border-black block"
                      style={{
                        backgroundColor: RUBIO_FINISH_META[state.stainFinish]?.color || '#D2B589',
                      }}
                    />
                  </div>
                  <select
                    id={`visualizer-finish-${placement}`}
                    value={state.stainFinish}
                    onChange={(e) =>
                      onChangeState((prev) => ({ ...prev, stainFinish: e.target.value }))
                    }
                    className="w-full h-[44px] bg-white text-black text-[0.86rem] px-3 font-normal focus:outline-none cursor-pointer"
                  >
                    {RUBIO_FINISH_GROUPS.map((grp) => (
                      <optgroup key={grp.group} label={grp.group}>
                        {grp.options.map((finishOpt) => (
                          <option key={finishOpt} value={finishOpt}>
                            {finishOpt === 'Custom Rubio Mix / Stain Finish'
                              ? 'Custom Rubio Mix / Stain (Enter Own Text)'
                              : finishOpt}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                </div>

                {state.stainFinish === 'Custom Rubio Mix / Stain Finish' && (
                  <input
                    type="text"
                    value={state.customFinishText}
                    onChange={(e) =>
                      onChangeState((prev) => ({ ...prev, customFinishText: e.target.value }))
                    }
                    placeholder="Enter custom Rubio Monocoat mix, stain, or sheen..."
                    className="w-full h-[42px] bg-white text-black text-[0.86rem] px-3.5 border-t border-black/20 font-light focus:outline-none focus:bg-[#CBCBCB]/20 placeholder:text-black/45"
                  />
                )}
              </div>

              {/* 04 / ARCHITECTURAL DIRECTION */}
              <div className="border border-black rounded-[9px] bg-white overflow-hidden flex flex-col">
                <label
                  htmlFor={`visualizer-style-${placement}`}
                  className="block bg-[#FDCB33] text-black border-b border-black py-2 px-3.5 text-[0.70rem] tracking-cad capitalize font-bold cursor-pointer"
                >
                  04 / Architectural Direction
                </label>
                <select
                  id={`visualizer-style-${placement}`}
                  value={state.designStyle}
                  onChange={(e) =>
                    onChangeState((prev) => ({ ...prev, designStyle: e.target.value }))
                  }
                  className="w-full h-[44px] bg-white text-black text-[0.86rem] px-3 font-normal focus:outline-none cursor-pointer"
                >
                  {DESIGN_STYLE_OPTIONS.map((styleOpt) => (
                    <option key={styleOpt} value={styleOpt}>
                      {styleOpt === 'Custom Direction'
                        ? 'Custom Direction (Enter Own Text)'
                        : styleOpt}
                    </option>
                  ))}
                </select>

                {state.designStyle === 'Custom Direction' && (
                  <input
                    type="text"
                    value={state.customStyleText}
                    onChange={(e) =>
                      onChangeState((prev) => ({ ...prev, customStyleText: e.target.value }))
                    }
                    placeholder="Describe your preferred architectural direction..."
                    className="w-full h-[42px] bg-white text-black text-[0.86rem] px-3.5 border-t border-black/20 font-light focus:outline-none focus:bg-[#FDCB33]/10 placeholder:text-black/45"
                  />
                )}
              </div>
            </div>

            {/* Row 3B: Full-Width Grouped Multi-Select 05 / SIGNATURE MILLWORK & JOINERY */}
            <div className="border border-black rounded-[9px] bg-white overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 bg-[#EF6922] text-black border-b border-black py-2 px-3.5 text-[0.70rem] tracking-cad capitalize font-bold select-none">
                <span>05 / Signature Millwork &amp; Joinery — Select Any Combination</span>
                <div className="flex items-center gap-2">
                  <span className="bg-white text-black border border-black rounded-[5px] px-2 py-0.5 text-[0.62rem]">
                    {selectedDetailsList.length} SELECTED
                  </span>
                  {selectedDetailsList.length > 0 && (
                    <button
                      type="button"
                      onClick={() =>
                        onChangeState((prev) => ({ ...prev, addedDetails: '', customDetailsText: '' }))
                      }
                      className="bg-black text-white hover:bg-white hover:text-black border border-black rounded-[5px] px-2 py-0.5 text-[0.62rem] transition-colors cursor-pointer"
                    >
                      Clear All
                    </button>
                  )}
                </div>
              </div>

              <div
                className="p-3.5 bg-white space-y-3"
                role="group"
                aria-label="Signature millwork and joinery details"
              >
                {ADDED_DETAILS_GROUPS.map((section, idx) => (
                  <div
                    key={section.group}
                    className={`flex flex-col sm:flex-row sm:items-start gap-2 sm:gap-3 ${
                      idx > 0 ? 'pt-3 border-t border-black/15' : ''
                    }`}
                  >
                    <span className="text-[0.64rem] tracking-cad capitalize font-semibold text-black/75 sm:w-[148px] sm:pt-1.5 shrink-0">
                      {section.group}
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {section.options.map((detailOpt) => {
                        const isSelected = selectedDetailsList.includes(detailOpt);
                        return (
                          <button
                            key={detailOpt}
                            type="button"
                            aria-pressed={isSelected}
                            onClick={() => toggleAddedDetail(detailOpt)}
                            className={`px-2.5 py-1.5 rounded-[7px] border border-black text-[0.74rem] transition-colors cursor-pointer inline-flex items-center gap-1.5 ${
                              isSelected
                                ? 'bg-[#EF6922] text-black font-medium'
                                : 'bg-white text-black hover:bg-[#CBCBCB]/60 font-light'
                            }`}
                          >
                            {isSelected && <Check className="w-3.5 h-3.5 shrink-0" />}
                            <span>{detailOpt}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>

              {hasCustomDetailSelected && (
                <input
                  type="text"
                  value={state.customDetailsText}
                  onChange={(e) =>
                    onChangeState((prev) => ({ ...prev, customDetailsText: e.target.value }))
                  }
                  placeholder="Enter custom door, drawer, hardware, or joinery details..."
                  className="w-full h-[42px] bg-white text-black text-[0.86rem] px-3.5 border-t border-black/20 font-light focus:outline-none focus:bg-[#EF6922]/10 placeholder:text-black/45"
                />
              )}
            </div>

            {/* Row 4: 05 / Room Photo or Sketch Upload (Unified Flush-Header Card) */}
            <div className="border border-black rounded-[9px] bg-white overflow-hidden">
              <label
                htmlFor={`visualizer-photo-${placement}`}
                className="block bg-[#CBCBCB] text-black border-b border-black py-2 px-3.5 text-[0.70rem] tracking-cad capitalize font-bold cursor-pointer"
              >
                06 / UPLOAD ROOM PHOTO OR HAND SKETCH (OPTIONAL)
              </label>
              <input
                id={`visualizer-photo-${placement}`}
                ref={photoInputRef}
                type="file"
                accept="image/*"
                onChange={handlePhotoUpload}
                className="hidden"
              />

              {!state.uploadedPhoto ? (
                <button
                  type="button"
                  onClick={() => photoInputRef.current?.click()}
                  className="w-full py-3 px-4 bg-white hover:bg-[#CBCBCB] text-[0.82rem] text-black flex items-center justify-center gap-2 transition-colors cursor-pointer font-normal"
                >
                  <Upload className="w-4 h-4 text-black shrink-0" />
                  <span>Upload a photo of your wall/alcove or a rough sketch</span>
                </button>
              ) : (
                <div className="flex items-center justify-between gap-3 p-3 bg-[#FDCB33]/20">
                  <div className="flex items-center gap-3 min-w-0">
                    <img
                      src={state.uploadedPhoto.dataUrl}
                      alt={state.uploadedPhoto.name}
                      className="w-12 h-12 rounded-[6px] border-[0.75px] border-black object-cover shrink-0 bg-white"
                    />
                    <div className="min-w-0">
                      <p className="text-[0.72rem] tracking-cad capitalize font-medium text-black truncate">
                        {state.uploadedPhoto.name}
                      </p>
                      <p className="text-[0.76rem] font-light text-black">
                        Will visualize piece inside this photo / sketch
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={handleClearPhoto}
                    className="p-2 rounded-[9px] border-[0.75px] border-black bg-white hover:bg-[#EF6922] text-black transition-colors cursor-pointer shrink-0"
                    aria-label="Remove uploaded room photo"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              )}
            </div>

            {errorMsg && (
              <div className="p-3.5 rounded-[9px] border border-black bg-[#EF6922] text-black text-[0.82rem] font-medium">
                {errorMsg}
              </div>
            )}

            {/* Row 5: Full-Width GENERATE CUSTOM CONCEPT Button */}
            <button
              type="button"
              disabled={isGenerating}
              onClick={() => runGeneration('new')}
              className={`w-full py-4 px-6 rounded-[9px] border border-black text-[0.80rem] tracking-cad capitalize font-medium transition-colors cursor-pointer flex items-center justify-center gap-2 ${
                isGenerating
                  ? 'bg-[#CBCBCB] text-black cursor-wait'
                  : 'bg-[#EF6922] text-black hover:bg-black hover:text-white'
              }`}
            >
              {isGenerating ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  <span>Generating Custom Concept...</span>
                </>
              ) : (
                <span>Generate Custom Concept</span>
              )}
            </button>

            {/* Row 6: Full-Width Flush-Header Concept Preview Stage (Matching Sheet A1 / Sheet 04) */}
            <div className="w-full border border-black rounded-[9px] bg-white overflow-hidden">
              {/* Flush Viewport Header Strip */}
              <div
                className={`w-full ${
                  activeConcept?.visualStyle === 'cad-2d'
                    ? 'bg-[#FDCB33] text-black'
                    : 'bg-[#27AAE0] text-black'
                } border-b border-black px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[0.70rem] tracking-cad capitalize font-medium select-none`}
              >
                <span>
                  {activeConcept
                    ? activeConcept.visualStyle === 'cad-2d'
                      ? 'Generated Sheet · 2D Elevation Sketch'
                      : 'Generated Sheet · 3D Realistic Rendering'
                    : 'CONCEPT PREVIEW STAGE · 16:9 SHEET'}
                </span>
                <span>
                  {activeConcept
                    ? `SAVED & SENT TO STUDIO (${activeConcept.timestamp})`
                    : 'Ready To Generate'}
                </span>
              </div>

              {/* Flush Full-Width Visual Canvas */}
              <div className="w-full cad-hatch-bg overflow-hidden min-h-[320px] sm:min-h-[440px] flex items-center justify-center relative">
                {isGenerating ? (
                  <div className="p-8 text-center space-y-3">
                    <div className="w-12 h-12 mx-auto rounded-[9px] border-[0.75px] border-black bg-[#EF6922] flex items-center justify-center animate-pulse">
                      <RefreshCw className="w-5 h-5 text-black animate-spin" />
                    </div>
                    <p className="text-[0.76rem] tracking-cad capitalize font-medium text-black">
                      Engineering Custom Concept Sheet...
                    </p>
                    <p className="text-[0.84rem] font-light text-black max-w-md mx-auto">
                      Applying {resolvedWoodSpecies}, {resolvedDesignStyle} &amp;{' '}
                      {resolvedAddedDetails} in{' '}
                      {state.visualStyle === 'cad-2d'
                        ? '2D elevation sketch format'
                        : '3D realistic rendering format'}
                      .
                    </p>
                  </div>
                ) : activeConcept ? (
                  <div className="w-full h-full relative group p-2 sm:p-4">
                    <img
                      src={activeConcept.imageUrl}
                      alt={activeConcept.summarySpec}
                      onClick={() => setFullscreenConcept(activeConcept)}
                      className="w-full max-h-[540px] object-contain cursor-zoom-in select-none mx-auto"
                    />
                    <div className="absolute bottom-4 right-4 flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleDownloadConcept(activeConcept)}
                        className="bg-white hover:bg-[#FDCB33] text-black border-[0.75px] border-black rounded-[9px] py-1.5 px-3.5 text-[0.68rem] tracking-cad capitalize font-medium flex items-center gap-1.5 cursor-pointer shadow-sm"
                        title="Download Concept PNG"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Save PNG</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setFullscreenConcept(activeConcept)}
                        className="bg-black hover:bg-[#EF6922] text-white hover:text-black border-[0.75px] border-black rounded-[9px] py-1.5 px-3.5 text-[0.68rem] tracking-cad capitalize font-medium flex items-center gap-1.5 cursor-pointer shadow-sm"
                        title="Zoom Fullscreen"
                      >
                        <Maximize2 className="w-3.5 h-3.5" />
                        <span>Zoom</span>
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="p-8 sm:p-12 text-center space-y-3">
                    <div className="w-11 h-11 mx-auto rounded-[9px] border-[0.75px] border-black bg-white flex items-center justify-center">
                      <ImageIcon className="w-5 h-5 text-black" />
                    </div>
                    <p className="text-[0.76rem] tracking-cad capitalize font-medium text-black">
                      Your Generated 3D Realistic Rendering Or 2D Elevation Sketch Will Appear Here
                    </p>
                    <p className="text-[0.84rem] font-light text-black max-w-md mx-auto">
                      Click any of the 4 signature templates above or describe your custom
                      piece and click GENERATE CUSTOM CONCEPT.
                    </p>
                  </div>
                )}
              </div>

              {/* Active Concept Controls: Automatic Dispatch Notice, Direct SMS/Email to Josh, Refine & Convert */}
              {activeConcept && (
                <div className="border-t border-black p-4 sm:p-5 bg-white space-y-3.5 text-left">
                  <div className="border-b border-black/15 pb-3 space-y-1">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[0.68rem] tracking-cad capitalize font-medium text-black">
                      <span>✓ LOGGED &amp; DISPATCHED TO JOSH ({OWNER_EMAIL})</span>
                      {activeConcept.publicPath && (
                        <a
                          href={activeConcept.publicPath}
                          target="_blank"
                          rel="noreferrer"
                          className="underline hover:text-[#EF6922]"
                        >
                          Direct Image Link ↗
                        </a>
                      )}
                    </div>
                    <p className="text-[0.82rem] font-light text-black">
                      {activeConcept.summarySpec}
                    </p>
                    {activeConcept.modelEngine && (
                      <p className="text-[0.65rem] tracking-cad capitalize text-black/65 font-medium pt-0.5">
                        ENGINE: {activeConcept.modelEngine}
                      </p>
                    )}
                  </div>

                  {/* Live Settings-Changed Banner so changing Timber / Style / Details applies directly to the active image */}
                  {hasSettingsChanged && (
                    <div className="bg-[#FDCB33]/35 border border-black rounded-[9px] px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                      <div className="space-y-0.5">
                        <span className="block text-[0.68rem] tracking-cad capitalize font-medium text-black">
                          Settings Updated — Ready To Apply To This Design
                        </span>
                        <span className="block text-[0.80rem] font-light text-black">
                          {resolvedWoodSpecies} · {resolvedDesignStyle} · {resolvedAddedDetails}
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={isGenerating}
                        onClick={() => runGeneration('refine')}
                        className="shrink-0 bg-[#FDCB33] hover:bg-black text-black hover:text-white border border-black rounded-[9px] px-4 py-2 text-[0.70rem] tracking-cad capitalize font-medium transition-colors cursor-pointer whitespace-nowrap"
                      >
                        Apply To This Image →
                      </button>
                    </div>
                  )}

                  {/* Direct Send Concept Link & Specs to Josh via SMS or Email */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <button
                      type="button"
                      onClick={() => handleDirectSendToJosh(activeConcept, 'sms')}
                      className="bg-[#FDCB33] hover:bg-black text-black hover:text-white text-[0.68rem] tracking-cad capitalize py-2.5 px-3 rounded-[9px] border-[0.75px] border-black font-medium transition-colors cursor-pointer flex items-center justify-center gap-1.5"
                    >
                      <MessageSquare className="w-3.5 h-3.5 shrink-0" />
                      <span>TEXT IMAGE LINK TO JOSH ({OWNER_PHONE_DISPLAY})</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDirectSendToJosh(activeConcept, 'email')}
                      className="bg-black hover:bg-[#EF6922] text-white hover:text-black text-[0.68rem] tracking-cad capitalize py-2.5 px-3 rounded-[9px] border-[0.75px] border-black font-medium transition-colors cursor-pointer flex items-center justify-center gap-1.5"
                    >
                      <Mail className="w-3.5 h-3.5 shrink-0" />
                      <span>Email Image Link To Josh</span>
                    </button>
                  </div>

                  {/* Iterative Refinement Input Bar */}
                  <div className="flex flex-col sm:flex-row gap-2.5">
                    <input
                      type="text"
                      value={refinementText}
                      onChange={(e) => setRefinementText(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' && !isGenerating && (refinementText.trim() || hasSettingsChanged)) {
                          e.preventDefault();
                          runGeneration('refine');
                        }
                      }}
                      placeholder="Refine this concept (e.g., 'Make it 96 inches wide' or 'Add brass toe-kick')..."
                      className="flex-1 h-[42px] bg-white text-black text-[0.84rem] px-3.5 rounded-[9px] border-[0.75px] border-black font-light focus:outline-none placeholder:text-black/45"
                    />
                    <button
                      type="button"
                      disabled={isGenerating || (!refinementText.trim() && !hasSettingsChanged)}
                      onClick={() => runGeneration('refine')}
                      className="shrink-0 bg-[#27AAE0] text-black disabled:opacity-50 hover:bg-black hover:text-white text-[0.70rem] tracking-cad capitalize px-5 py-2.5 rounded-[9px] border-[0.75px] border-black font-medium transition-colors cursor-pointer whitespace-nowrap"
                    >
                      {hasSettingsChanged && !refinementText.trim()
                        ? 'Apply Updated Settings'
                        : 'Refine Image'}
                    </button>
                  </div>

                  {/* One-Click Style Conversion + Send to Inquiry */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <button
                      type="button"
                      disabled={isGenerating}
                      onClick={() =>
                        runGeneration(
                          'refine',
                          activeConcept.visualStyle === 'cad-2d' ? 'render-3d' : 'cad-2d'
                        )
                      }
                      className="bg-white hover:bg-[#CBCBCB] text-black text-[0.68rem] tracking-cad capitalize py-2 px-3.5 rounded-[9px] border-[0.75px] border-black font-medium transition-colors cursor-pointer"
                    >
                      {activeConcept.visualStyle === 'cad-2d'
                        ? 'CONVERT THIS TO 3D REALISTIC RENDERING →'
                        : 'CONVERT THIS TO 2D ELEVATION SKETCH →'}
                    </button>

                    {(placement === 'visualizer' || placement === 'methodology') &&
                      onSendToInquiry && (
                        <button
                          type="button"
                          onClick={() => onSendToInquiry(activeConcept)}
                          className="bg-[#EF6922] hover:bg-black text-black hover:text-white text-[0.70rem] tracking-cad capitalize py-2.5 px-4 rounded-[9px] border-[0.75px] border-black font-medium transition-colors cursor-pointer inline-flex items-center gap-1.5"
                        >
                          <span>Open In Page 05 Commission Inquiry</span>
                          <ArrowRight className="w-3.5 h-3.5" />
                        </button>
                      )}

                    {placement === 'inquire' && onApplyToInquiryForm && (
                      <button
                        type="button"
                        onClick={() => {
                          onApplyToInquiryForm(activeConcept);
                          setSyncedNotice(true);
                          setTimeout(() => setSyncedNotice(false), 2500);
                        }}
                        className="bg-[#FDCB33] hover:bg-black text-black hover:text-white text-[0.70rem] tracking-cad capitalize py-2 px-3.5 rounded-[9px] border-[0.75px] border-black font-medium transition-colors cursor-pointer inline-flex items-center gap-1.5"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>
                          {syncedNotice
                            ? 'Concept Specs Copied To Inquiry Form'
                            : 'Insert Specs Into Inquiry Form Below'}
                        </span>
                      </button>
                    )}
                  </div>

                  {/* Concept History Strip if multiple variations generated */}
                  {state.history.length > 1 && (
                    <div className="pt-2 border-t border-black/20 flex items-center gap-2.5 overflow-x-auto">
                      <span className="text-[0.66rem] tracking-cad capitalize font-medium text-black shrink-0">
                        VARIATIONS ({state.history.length}):
                      </span>
                      {state.history.map((item) => {
                        const isSelected = item.id === activeConcept.id;
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() =>
                              onChangeState((prev) => ({ ...prev, activeConceptId: item.id }))
                            }
                            className={`relative rounded-[6px] overflow-hidden border-[0.75px] border-black shrink-0 cursor-pointer transition-all ${
                              isSelected ? 'ring-2 ring-[#EF6922] opacity-100' : 'opacity-60 hover:opacity-100'
                            }`}
                          >
                            <img
                              src={item.imageUrl}
                              alt={item.summarySpec}
                              className="w-16 h-10 object-cover bg-white"
                            />
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Studio Concept Archive Modal (Allows Josh to view & download all customer-generated images) */}
      {showArchiveModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-1.5 sm:p-2.5"
          onClick={() => setShowArchiveModal(false)}
        >
          <div
            className="w-full max-w-[96vw] max-h-[94vh] bg-white border-[1.5px] border-black rounded-[9px] flex flex-col overflow-hidden text-left"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="bg-black text-white border-b-[1.5px] border-black px-5 py-3 flex items-center justify-between gap-2 shrink-0">
              <span className="text-[0.76rem] tracking-cad capitalize font-medium">
                Studio Concept Log — All Generated Customer Visualizations
              </span>
              <button
                type="button"
                onClick={() => setShowArchiveModal(false)}
                className="bg-white text-black border-[0.75px] border-black rounded-[6px] px-3 py-1 text-[0.68rem] tracking-cad capitalize font-medium cursor-pointer"
              >
                CLOSE [X]
              </button>
            </div>

            <div className="p-5 sm:p-6 flex flex-col gap-4 flex-1 overflow-hidden">
              <p className="text-[0.86rem] font-light text-black shrink-0">
                Every image generated through the Custom Concept Visualizer is automatically saved to
                the studio server and dispatched to <strong className="font-medium">{OWNER_EMAIL}</strong>.
              </p>

              <div className="flex-1 overflow-y-auto space-y-3 pr-1">
              {loadingArchive ? (
                <div className="p-8 text-center text-[0.78rem] tracking-cad capitalize font-medium">
                  Loading Saved Customer Concepts...
                </div>
              ) : archiveList.length === 0 ? (
                <div className="p-8 border border-black rounded-[9px] text-center text-[0.84rem] font-light text-black">
                  No customer concepts have been generated yet in this session.
                </div>
              ) : (
                archiveList.map((entry) => (
                  <div
                    key={entry.id}
                    className="border border-black rounded-[9px] p-3.5 bg-white grid grid-cols-1 sm:grid-cols-12 gap-4 items-center"
                  >
                    <a
                      href={entry.publicPath}
                      target="_blank"
                      rel="noreferrer"
                      className="sm:col-span-4 h-[110px] border-[0.75px] border-black rounded-[6px] overflow-hidden bg-white flex items-center justify-center"
                    >
                      <img
                        src={entry.publicPath}
                        alt={entry.summarySpec}
                        className="w-full h-full object-cover"
                      />
                    </a>
                    <div className="sm:col-span-8 space-y-1.5">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[0.68rem] tracking-cad capitalize font-medium text-black">
                        <span>
                          {entry.woodSpecies} · {entry.designStyle}
                          {entry.addedDetails ? ` · ${entry.addedDetails}` : ''}
                        </span>
                        <span>{entry.createdAt}</span>
                      </div>
                      <p className="text-[0.86rem] font-normal text-black">
                        &ldquo;{entry.ideaPrompt}&rdquo;
                      </p>
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <a
                          href={`/api/download-concept/${encodeURIComponent(entry.filename)}`}
                          download={`casegoods-${entry.filename}`}
                          className="bg-[#FDCB33] text-black border-[0.75px] border-black rounded-[6px] px-3 py-1 text-[0.66rem] tracking-cad capitalize font-medium"
                        >
                          Download Image
                        </a>
                        <a
                          href={entry.publicPath}
                          target="_blank"
                          rel="noreferrer"
                          className="bg-white text-black border-[0.75px] border-black rounded-[6px] px-3 py-1 text-[0.66rem] tracking-cad capitalize font-medium"
                        >
                          Open Full Image ↗
                        </a>
                      </div>
                    </div>
                  </div>
                ))
              )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Fullscreen Lightbox Modal for Generated Concept */}
      {fullscreenConcept && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-black/85 backdrop-blur-sm flex items-center justify-center p-1 sm:p-2"
          onClick={() => setFullscreenConcept(null)}
        >
          <div
            className="w-full max-w-[98vw] max-h-[97vh] bg-white border-[1.5px] border-black rounded-[9px] p-2 sm:p-3.5 space-y-2.5 flex flex-col overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Top 3-Zone Architectural Header:
                [Left Box: Project Name/Number] — [Center: Casegoods Logo] — [Right Box: Drawing/Rendering Name] */}
            <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] items-center gap-3 select-none">
              {/* Left Box: Project Name or Number */}
              <div className="bg-[#EF6922] text-black border border-black rounded-[9px] px-4 py-2.5 flex items-center justify-start text-left overflow-hidden">
                <span className="text-[0.74rem] tracking-cad capitalize font-medium truncate">
                  {fullscreenConcept.id.toUpperCase()} — {fullscreenConcept.woodSpecies}
                </span>
              </div>

              {/* Center: Casegoods Logo */}
              <div className="flex items-center justify-center px-2">
                <img
                  src={ASSETS.brand.logoFull}
                  alt="casegoods — handcrafted in omaha"
                  className="h-12 sm:h-14 w-auto object-contain select-none"
                  referrerPolicy="no-referrer"
                />
              </div>

              {/* Right Box: What Drawing or Rendering It Is + Actions */}
              <div className="flex items-center justify-end gap-2">
                <div
                  className={`flex-1 ${
                    fullscreenConcept.visualStyle === 'cad-2d'
                      ? 'bg-[#FDCB33] text-black'
                      : 'bg-[#27AAE0] text-black'
                  } border border-black rounded-[9px] px-4 py-2.5 flex items-center justify-center text-center overflow-hidden`}
                >
                  <span className="text-[0.72rem] tracking-cad capitalize font-medium truncate">
                    {fullscreenConcept.visualStyle === 'cad-2d'
                      ? '2D CAD Elevation Sketch'
                      : '3D Hardwood Rendering'}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => handleDownloadConcept(fullscreenConcept)}
                  className="bg-[#FDCB33] hover:bg-black text-black hover:text-white border-[0.75px] border-black py-2.5 px-3 rounded-[9px] text-[0.68rem] tracking-cad capitalize font-medium cursor-pointer shrink-0"
                >
                  Save PNG
                </button>
                <button
                  type="button"
                  onClick={() => setFullscreenConcept(null)}
                  className="bg-white hover:bg-black text-black hover:text-white border-[0.75px] border-black py-2.5 px-3 rounded-[9px] text-[0.68rem] tracking-cad capitalize font-medium cursor-pointer shrink-0"
                >
                  Close
                </button>
              </div>
            </div>

            <div className="bg-white border border-black rounded-[9px] p-2 sm:p-3 flex-1 min-h-0 flex items-center justify-center overflow-hidden">
              <img
                src={fullscreenConcept.imageUrl}
                alt={fullscreenConcept.summarySpec}
                className="w-full h-full max-h-[78vh] object-contain select-none"
              />
            </div>

            <p className="text-[0.84rem] font-light text-black text-left px-1">
              {fullscreenConcept.summarySpec}
            </p>
          </div>
        </div>
      )}
    </div>
  );
};
