import hashlib
import re
from datetime import datetime, timezone
from typing import Optional

# Keep keywords specific; short tokens are matched with word boundaries to avoid false positives (e.g. "STA" in "Staff").
VLSI_KEYWORDS = [
    "rtl", "asic", "soc", "vlsi", "physical design", "place and route", "pnr",
    "verification", "uvm", "dft", "synthesis", "fpga", "emulation", "analog",
    "mixed signal", "layout", "standard cell", "static timing", "timing closure",
    "hdl", "verilog", "systemverilog", "design verification", "silicon", "semiconductor",
    "ip design", "tapeout", "rtl design", "dv engineer", "physical design engineer",
    "serdes", "pll", "adc", "dac", "ddr", "pcie", "cxl", "chiplet", "signoff"
]
VLSI_SHORT_KEYWORDS = ["rtl", "asic", "soc", "dft", "uvm", "fpga", "pnr", "pd", "dv", "sta", "eda", "hdl", "ip"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def make_job_uid(company: str, source_job_id: Optional[str], title: str, location: str, apply_url: str) -> str:
    # Prefer stable ATS/source ID when present.
    if source_job_id:
        raw = f"{company.strip().lower()}|{source_job_id.strip()}"
    else:
        raw = f"{company.strip().lower()}|{title.strip().lower()}|{location.strip().lower()}|{apply_url.strip()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def clean_text(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip()


def _contains_keyword(text: str, kw: str) -> bool:
    if kw in VLSI_SHORT_KEYWORDS:
        return re.search(rf"\b{re.escape(kw)}\b", text, flags=re.IGNORECASE) is not None
    return kw.lower() in text.lower()


def infer_domain_tags(title: str, department: str = "", description: str = "") -> str:
    text = f"{title} {department} {description}"
    tl = text.lower()
    tags = []
    mapping = {
        "RTL": ["rtl", "logic design", "microarchitecture", "verilog", "systemverilog"],
        "Verification": ["verification", "uvm", "design verification", "testbench", r"\bdv\b"],
        "Physical Design": ["physical design", "place and route", "pnr", "floorplan", "cts", "apr"],
        "DFT": [r"\bdft\b", "scan", "bist", "atpg"],
        "Analog": ["analog", "mixed signal", "mixed-signal", "serdes", "pll", "adc", "dac"],
        "STA": ["static timing", "timing closure", "signoff timing", r"\bsta\b"],
        "FPGA": [r"\bfpga\b", "emulation", "prototyping"],
        "Silicon": ["silicon", "post-silicon", "validation", "bringup", "tapeout"],
    }
    for tag, kws in mapping.items():
        for k in kws:
            if k.startswith(r"\b"):
                if re.search(k, text, flags=re.IGNORECASE):
                    tags.append(tag)
                    break
            elif k.lower() in tl:
                tags.append(tag)
                break
    return ",".join(tags)


def is_vlsi_relevant(title: str, department: str = "", description: str = "") -> bool:
    text = f"{title} {department} {description}"
    tl = text.lower()
    for kw in VLSI_KEYWORDS:
        if kw.lower() in tl:
            return True
    for kw in VLSI_SHORT_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", text, flags=re.IGNORECASE):
            return True
    return False
