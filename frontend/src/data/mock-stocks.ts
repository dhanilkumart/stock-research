// MOCK/DEMO DATA — replace with the real `stocks` query. Shape mirrors the backend stock record.
import type { ListingStatus, Stock } from "@/types/stock";
import { hashString, mulberry32 } from "./mock-random";

export const MOCK_INDUSTRIES = [
  "IT - Software",
  "Banks - Private Sector",
  "Banks - Public Sector",
  "Finance - NBFC",
  "Pharmaceuticals",
  "FMCG",
  "Refineries",
  "Automobiles - Passenger Cars",
  "Automobiles - Two Wheelers",
  "Auto Ancillaries",
  "Steel",
  "Non-Ferrous Metals",
  "Cement",
  "Power Generation",
  "Telecom - Services",
  "Chemicals",
  "Capital Goods",
  "Construction & Engineering",
  "Realty",
  "Textiles",
  "Retail",
  "Paints",
  "Mining",
  "Ports & Logistics",
  "Airlines",
] as const;

type Seed = [string, string, string | null, ListingStatus?];

const REAL: Seed[] = [
  ["Reliance Industries Ltd", "RELIANCE", "Refineries"],
  ["Tata Consultancy Services Ltd", "TCS", "IT - Software"],
  ["HDFC Bank Ltd", "HDFCBANK", "Banks - Private Sector"],
  ["Infosys Ltd", "INFY", "IT - Software"],
  ["ICICI Bank Ltd", "ICICIBANK", "Banks - Private Sector"],
  ["Hindustan Unilever Ltd", "HINDUNILVR", "FMCG"],
  ["ITC Ltd", "ITC", "FMCG"],
  ["State Bank of India", "SBIN", "Banks - Public Sector"],
  ["Bharti Airtel Ltd", "BHARTIARTL", "Telecom - Services"],
  ["Larsen & Toubro Ltd", "LT", "Construction & Engineering"],
  ["Kotak Mahindra Bank Ltd", "KOTAKBANK", "Banks - Private Sector"],
  ["Axis Bank Ltd", "AXISBANK", "Banks - Private Sector"],
  ["Bajaj Finance Ltd", "BAJFINANCE", "Finance - NBFC"],
  ["Asian Paints Ltd", "ASIANPAINT", "Paints"],
  ["Maruti Suzuki India Ltd", "MARUTI", "Automobiles - Passenger Cars"],
  ["Sun Pharmaceutical Industries Ltd", "SUNPHARMA", "Pharmaceuticals"],
  ["Titan Company Ltd", "TITAN", "Retail"],
  ["UltraTech Cement Ltd", "ULTRACEMCO", "Cement"],
  ["Wipro Ltd", "WIPRO", "IT - Software"],
  ["HCL Technologies Ltd", "HCLTECH", "IT - Software"],
  ["Tech Mahindra Ltd", "TECHM", "IT - Software"],
  ["Nestle India Ltd", "NESTLEIND", "FMCG"],
  ["Tata Motors Ltd", "TATAMOTORS", "Automobiles - Passenger Cars"],
  ["Tata Steel Ltd", "TATASTEEL", "Steel"],
  ["JSW Steel Ltd", "JSWSTEEL", "Steel"],
  ["NTPC Ltd", "NTPC", "Power Generation"],
  ["Power Grid Corporation of India Ltd", "POWERGRID", "Power Generation"],
  ["Oil & Natural Gas Corporation Ltd", "ONGC", "Refineries"],
  ["Coal India Ltd", "COALINDIA", "Mining"],
  ["Adani Enterprises Ltd", "ADANIENT", null],
  ["Adani Ports and Special Economic Zone Ltd", "ADANIPORTS", "Ports & Logistics"],
  ["Bajaj Auto Ltd", "BAJAJ-AUTO", "Automobiles - Two Wheelers"],
  ["Hero MotoCorp Ltd", "HEROMOTOCO", "Automobiles - Two Wheelers"],
  ["Eicher Motors Ltd", "EICHERMOT", "Automobiles - Two Wheelers"],
  ["Mahindra & Mahindra Ltd", "M&M", "Automobiles - Passenger Cars"],
  ["Dr. Reddy's Laboratories Ltd", "DRREDDY", "Pharmaceuticals"],
  ["Cipla Ltd", "CIPLA", "Pharmaceuticals"],
  ["Divi's Laboratories Ltd", "DIVISLAB", "Pharmaceuticals"],
  ["Grasim Industries Ltd", "GRASIM", "Cement"],
  ["Hindalco Industries Ltd", "HINDALCO", "Non-Ferrous Metals"],
  ["Britannia Industries Ltd", "BRITANNIA", "FMCG"],
  ["Dabur India Ltd", "DABUR", "FMCG"],
  ["Pidilite Industries Ltd", "PIDILITIND", "Chemicals"],
  ["SRF Ltd", "SRF", "Chemicals"],
  ["Havells India Ltd", "HAVELLS", "Capital Goods"],
  ["Siemens Ltd", "SIEMENS", "Capital Goods"],
  ["ABB India Ltd", "ABB", "Capital Goods"],
  ["DLF Ltd", "DLF", "Realty"],
  ["Godrej Properties Ltd", "GODREJPROP", "Realty"],
  ["IndusInd Bank Ltd", "INDUSINDBK", "Banks - Private Sector"],
  ["Bank of Baroda", "BANKBARODA", "Banks - Public Sector"],
  ["Punjab National Bank", "PNB", "Banks - Public Sector"],
  ["Vodafone Idea Ltd", "IDEA", "Telecom - Services"],
  ["Yes Bank Ltd", "YESBANK", "Banks - Private Sector"],
  ["Page Industries Ltd", "PAGEIND", "Textiles"],
  ["Trent Ltd", "TRENT", "Retail"],
  ["Avenue Supermarts Ltd", "DMART", "Retail"],
  ["LTIMindtree Ltd", "LTIM", "IT - Software"],
  ["Persistent Systems Ltd", "PERSISTENT", "IT - Software"],
  ["Coforge Ltd", "COFORGE", "IT - Software"],
  ["Bosch Ltd", "BOSCHLTD", "Auto Ancillaries"],
  ["Motherson Sumi Wiring India Ltd", "MSUMI", "Auto Ancillaries"],
  ["InterGlobe Aviation Ltd", "INDIGO", "Airlines"],
  ["Jet Airways (India) Ltd", "JETAIRWAYS", "Airlines", "suspended"],
  ["Reliance Communications Ltd", "RCOM", "Telecom - Services", "delisted"],
  ["Arvind Ltd", "ARVIND", "Textiles"],
  ["Vedanta Ltd", "VEDL", "Non-Ferrous Metals"],
  ["Shree Cement Ltd", "SHREECEM", "Cement"],
  ["Tata Power Company Ltd", "TATAPOWER", "Power Generation"],
  ["Berger Paints India Ltd", "BERGEPAINT", "Paints"],
];

const PREFIX = [
  "Shree",
  "Bharat",
  "Sapta",
  "Kaveri",
  "Narmada",
  "Indus",
  "Vishal",
  "Surya",
  "Ganga",
  "Anand",
  "Om",
  "Shakti",
  "Mahalaxmi",
  "Deccan",
  "Konkan",
  "Sahyadri",
  "Aravali",
  "Prakash",
  "Amrit",
  "Navkar",
  "Kalpataru",
  "Sundaram",
  "Jai",
  "Vardhman",
  "Rajshree",
  "Himalaya",
  "Nilkamal",
  "Tirupati",
  "Udaan",
  "Pragati",
];
const SUFFIX: Record<string, string[]> = {
  "IT - Software": ["Infotech", "Softsys", "Technologies", "Digital"],
  "Banks - Private Sector": ["Bank", "Small Finance Bank"],
  "Banks - Public Sector": ["Bank"],
  "Finance - NBFC": ["Finance", "Capital", "Fincorp", "Credit"],
  Pharmaceuticals: ["Pharma", "Lifesciences", "Remedies", "Labs"],
  FMCG: ["Foods", "Consumer Products", "Agro"],
  Refineries: ["Petrochem", "Refineries"],
  "Automobiles - Passenger Cars": ["Motors"],
  "Automobiles - Two Wheelers": ["Auto"],
  "Auto Ancillaries": ["Auto Components", "Forgings", "Bearings"],
  Steel: ["Steel", "Ispat", "Alloys"],
  "Non-Ferrous Metals": ["Metals", "Copper"],
  Cement: ["Cement"],
  "Power Generation": ["Power", "Energy", "Green Energy"],
  "Telecom - Services": ["Telelink", "Networks"],
  Chemicals: ["Chemicals", "Organics", "Speciality Chem"],
  "Capital Goods": ["Engineering", "Electricals", "Industries"],
  "Construction & Engineering": ["Infra", "Constructions", "Projects"],
  Realty: ["Realty", "Estates", "Developers"],
  Textiles: ["Textiles", "Spinning Mills", "Fabrics"],
  Retail: ["Retail", "Lifestyle"],
  Paints: ["Paints", "Coatings"],
  Mining: ["Minerals", "Mining"],
  "Ports & Logistics": ["Logistics", "Shipping"],
  Airlines: ["Aviation"],
};

const ALNUM = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";

function buildStocks(): Stock[] {
  const rng = mulberry32(hashString("kosha-mock-universe"));
  const out: Stock[] = [];
  const used = new Set<string>();

  const push = (name: string, sym: string, industry: string | null, status?: ListingStatus) => {
    used.add(sym);
    const i = out.length;
    let isin = "INE";
    for (let k = 0; k < 6; k++) isin += ALNUM[Math.floor(rng() * ALNUM.length)];
    isin += `01${Math.floor(rng() * 10)}`;
    const r = rng();
    out.push({
      id: `stk_${String(i + 1).padStart(5, "0")}`,
      canonical_name: name,
      nse_symbol: sym,
      bse_code: String(500000 + Math.floor(rng() * 44000)),
      isin,
      dhan_security_id: String(1000 + Math.floor(rng() * 28000)),
      industry,
      listing_status: status ?? (r < 0.04 ? "suspended" : r < 0.06 ? "delisted" : "active"),
    });
  };

  REAL.forEach(([n, s, ind, st]) => push(n, s, ind, st ?? "active"));

  while (out.length < 520) {
    const ind = MOCK_INDUSTRIES[Math.floor(rng() * MOCK_INDUSTRIES.length)]!;
    const pre = PREFIX[Math.floor(rng() * PREFIX.length)]!;
    const sufs = SUFFIX[ind]!;
    const suf = sufs[Math.floor(rng() * sufs.length)]!;
    const name = `${pre} ${suf} Ltd`;
    let sym = (pre.slice(0, 5) + suf.replace(/[^A-Za-z]/g, "").slice(0, 5)).toUpperCase();
    if (used.has(sym)) sym = `${sym.slice(0, 8)}${Math.floor(rng() * 90 + 10)}`;
    if (used.has(sym)) continue;
    push(name, sym, rng() < 0.03 ? null : ind);
  }
  return out;
}

export const mockStocks: Stock[] = buildStocks();
