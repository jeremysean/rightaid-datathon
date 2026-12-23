"""Generates a 2-page policy brief in Bahasa Indonesia via Azure OpenAI.
Falls back to a template-based brief if Azure OpenAI is not configured.
"""
import re

import pandas as pd

from config import settings

SCENARIO_LABELS = {
    "normal": "Kondisi Normal",
    "phk": "PHK Massal, Sektor Manufaktur",
    "bencana": "Pasca-Bencana",
}

_FALLBACK_TEMPLATE = """**1. RINGKASAN TEMUAN UTAMA**

RightAid menganalisis {total_records:,} rumah tangga di **{province}** dalam skenario **{scenario_label}**. {source_note}

- **Exclusion error** (rumah tangga layak yang terlewat): model ML **{ml_exclusion_err:.1f}%**, PMT konvensional **{pmt_exclusion_err:.1f}%**.
- **Inclusion error** (rumah tangga tidak layak yang terpilih): model ML **{ml_inclusion_err:.1f}%**, PMT **{pmt_inclusion_err:.1f}%**.
- **F1-score**: model ML **{ml_f1:.4f}**, PMT **{pmt_f1:.4f}**. AUC-ROC model ML: {ml_auc:.4f}.
- **Rumah tangga yang terkena guncangan simulasi**: **{shock_pct:.1f}%** dari sampel.

---

**2. PROFIL RUMAH TANGGA LAYAK YANG TERLEWAT PMT**

{profile}

---

**3. REKOMENDASI TINDAK LANJUT**

1. **Verifikasi lapangan**: Mulai dari {recovered:,} rumah tangga yang dinilai layak oleh model ML dan tidak layak oleh PMT. Urutkan dari probabilitas tertinggi.

2. **Integrasi data lintas sektor**: Gunakan data PHK dari BPJS Ketenagakerjaan, data bencana dari BNPB, dan perubahan anggota keluarga dari Dukcapil sebagai pemicu pembaruan data.

3. **Tinjau bobot PMT**: Periksa bobot aset statis seperti kendaraan dan bangunan, karena aset tidak langsung berubah saat pendapatan turun.

4. **Uji pada data nyata**: Bandingkan kedua metode pada data survei rumah tangga sebelum hasil ini dipakai untuk keputusan penyaluran.

---
*{footer}*
"""

_SOURCE_NOTES = {
    "generated": "Semua rumah tangga bersifat sintetis, dibangkitkan dari distribusi Susenas dan DHS.",
    "uploaded": "Data berasal dari berkas yang diunggah pengguna.",
}


def profile_missed(eng: pd.DataFrame) -> dict:
    """Describe eligible households that PMT leaves out, from the analysed records themselves."""
    missed = eng[(eng["bottom40"] == 1) & (eng["pmt_pred"] == 0)]
    stats = {
        "missed_n": len(missed),
        "recovered": int(((eng["pred_elig"] == 1) & (eng["pmt_pred"] == 0)).sum()),
        "shock_pct": float((eng["is_anomaly"] == 1).mean() * 100),
    }
    if len(missed):
        stats |= {
            "missed_age": float(missed["usia_kepala_keluarga"].median()),
            "missed_rural_pct": float((missed["urban_rural"] == 2).mean() * 100),
            "missed_motor_pct": float((missed["kepemilikan_motor"] == 1).mean() * 100),
            "missed_jobless_pct": float((missed["status_pekerjaan_kk"] == 0).mean() * 100),
            "missed_shock_pct": float((missed["is_anomaly"] == 1).mean() * 100),
        }
    return stats


def _profile_text(stats: dict) -> str:
    if not stats["missed_n"]:
        return "PMT tidak melewatkan rumah tangga layak dalam data ini."
    return "\n".join([
        f"PMT melewatkan **{stats['missed_n']:,}** rumah tangga layak dalam data ini:",
        "",
        f"- Median usia kepala keluarga: {stats['missed_age']:.0f} tahun",
        f"- Tinggal di perdesaan: {stats['missed_rural_pct']:.0f}%",
        f"- Memiliki sepeda motor: {stats['missed_motor_pct']:.0f}%",
        f"- Kepala keluarga tidak bekerja: {stats['missed_jobless_pct']:.0f}%",
        f"- Terkena guncangan simulasi: {stats['missed_shock_pct']:.0f}%",
    ])


def _indonesian_numbers(text: str) -> str:
    """5,000 and 1.8 become 5.000 and 1,8."""
    return re.sub(r"\d[\d.,]*\d", lambda m: m[0].translate(str.maketrans(",.", ".,")), text)


def _title(province: str, scenario_label: str) -> str:
    return f"Policy Brief: Analisis Mis-Targeting Bansos, {province} ({scenario_label})"


def _build_fallback(province: str, scenario: str, stats: dict, source: str) -> dict:
    scenario_label = SCENARIO_LABELS.get(scenario, scenario)
    content = _FALLBACK_TEMPLATE.format(
        province=province,
        scenario_label=scenario_label,
        source_note=_SOURCE_NOTES[source],
        profile=_profile_text(stats),
        footer="Dibuat dari template RightAid dengan angka dari sesi analisis ini.",
        **stats,
    )
    return {"title": _title(province, scenario_label), "content": _indonesian_numbers(content)}


def generate(province: str, scenario: str, stats: dict, source: str = "generated") -> dict:
    """
    stats: total_records, pmt/ml_exclusion_err, pmt/ml_inclusion_err, ml_f1, ml_auc,
    pmt_f1, plus everything profile_missed() returns.
    """
    # Use Azure OpenAI only if fully configured
    if not settings.AZURE_OPENAI_ENDPOINT or not settings.AZURE_OPENAI_KEY:
        return _build_fallback(province, scenario, stats, source)

    try:
        from openai import AzureOpenAI
        client = AzureOpenAI(
            azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
            api_key=settings.AZURE_OPENAI_KEY,
            api_version="2024-02-01",
        )
        scenario_label = SCENARIO_LABELS.get(scenario, scenario)
        prompt = f"""Anda adalah analis kebijakan sosial senior di Indonesia.
Buatkan policy brief dua halaman dalam Bahasa Indonesia yang profesional berdasarkan
hasil simulasi sistem RightAid ML-PMT Refresher untuk {province} dalam skenario {scenario_label}.

Data hasil simulasi:
- Total rumah tangga dianalisis: {stats.get('total_records', 10000):,}
- Exclusion error PMT konvensional (yang layak tapi terlewat): {stats.get('pmt_exclusion_err', 0):.2f}%
- Exclusion error model ML: {stats.get('ml_exclusion_err', 0):.2f}%
- Inclusion error PMT konvensional: {stats.get('pmt_inclusion_err', 0):.2f}%
- Inclusion error model ML: {stats.get('ml_inclusion_err', 0):.2f}%
- Rumah tangga yang terkena guncangan simulasi: {stats['shock_pct']:.1f}%
- F1-score model ML: {stats.get('ml_f1', 0):.4f} vs PMT: {stats.get('pmt_f1', 0):.4f}
- AUC model ML: {stats.get('ml_auc', 0):.4f}
- Sumber data: {_SOURCE_NOTES[source]}
- {_profile_text(stats)}

Susun policy brief dengan struktur berikut (gunakan heading yang jelas):

1. RINGKASAN TEMUAN UTAMA
   Deskripsikan tingkat mis-targeting PMT konvensional vs model ML untuk {province}
   dalam skenario {scenario_label}. Sebutkan angka konkret.

2. PROFIL DEMOGRAFIS TERDAMPAK
   Jelaskan karakteristik kelompok yang paling sering terlewat (excluded) oleh PMT
   hanya berdasarkan data profil di atas.

3. REKOMENDASI TINDAK LANJUT
   Berikan 3-4 rekomendasi kebijakan yang dapat segera ditindaklanjuti oleh
   Kemensos/Dinsos dalam 6 bulan ke depan.

Jangan menambahkan angka atau temuan di luar data di atas. Gunakan bahasa yang dapat dipahami oleh pejabat non-teknis. Maksimal 600 kata."""

        response = client.chat.completions.create(
            model=settings.AZURE_OPENAI_DEPLOYMENT,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=1500,
            temperature=0.4,
        )
        content = response.choices[0].message.content
        title = _title(province, scenario_label)
        return {"title": title, "content": content}

    except Exception:
        # Fallback if Azure OpenAI call fails for any reason
        return _build_fallback(province, scenario, stats, source)
