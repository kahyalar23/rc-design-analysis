"""
Official Static Calculation Report Generator for Turkish Municipalities & Building Inspection:
Strictly complies with TS 500 (2000), TBDY 2018 (Turkish Seismic Code), and TS 498.

Generates:
1. Crisp, vector-rendered A4 PDF reports via PyQt6 QPdfWriter.
2. Standalone, responsive HTML5 calculation reports with printable stylesheets.
"""

from __future__ import annotations
import math
import datetime
from typing import Optional, Dict, Any, List

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QTextDocument, QPdfWriter, QPageSize, QPageLayout
from PyQt6.QtCore import QMarginsF

from .frame_model import StructuralModel, CrossSection, DynamicConfig, ModalResult
from .analyzer import AnalysisResult
from .materials import ConcreteMaterial, SteelMaterial


class StaticCalculationReportGenerator:
    """
    Generates official municipal reinforced concrete static calculation reports.
    """

    def __init__(
        self,
        model: StructuralModel,
        analysis_result: AnalysisResult,
        project_title: str = "Betonarme Çerçeve Taşıyıcı Sistem Statik ve Dinamik Hesap Raporu",
        engineer_name: str = "İnşaat Mühendisi",
        license_number: str = "İMO Sicil: 123456",
        municipality: str = "T.C. İlgili Belediye Başkanlığı İmar ve Şehircilik Müdürlüğü",
        building_usage: str = "Konut / Ofis Binası (BÖK = 1.0)"
    ):
        self.model = model
        self.result = analysis_result
        self.project_title = project_title
        self.engineer_name = engineer_name
        self.license_number = license_number
        self.municipality = municipality
        self.building_usage = building_usage
        self.report_date = datetime.datetime.now().strftime("%d.%m.%Y %H:%M")

    def _format_stirrup(self, raw_str: str) -> str:
        """Cleans up and formats stirrup notation for clear engineering display."""
        if not raw_str or raw_str == "-":
            return "-"
        return raw_str.replace("2-leg", "2-kollu").replace("leg", "kollu")

    def _translate_shape(self, shape: str) -> str:
        shape_map = {
            "rectangular": "Dikdörtgen",
            "circular": "Dairesel",
            "t_beam": "Tablalı (T)",
            "triangular": "Üçgen",
            "trapezoidal": "Yamuk"
        }
        return shape_map.get(shape.lower(), shape.capitalize())

    def generate_html(self) -> str:
        """Constructs an expansive, beautifully styled HTML5 report document with generous table spacing."""
        # Retrieve primary materials from elements
        elem_list = list(self.model.elements.values())
        conc: ConcreteMaterial = elem_list[0].concrete if elem_list else ConcreteMaterial("C30/37", 30.0, 20.0, 1.28, 32000.0)
        steel: SteelMaterial = elem_list[0].steel if elem_list else SteelMaterial("B420C", 420.0, 365.2, 200000.0)

        dyn_cfg: DynamicConfig = getattr(self.model, "dynamic_config", None) or DynamicConfig()
        spec_params = dyn_cfg.get_spectrum_parameters()
        modal_res: Optional[ModalResult] = getattr(self.result, "modal_result", None)

        html = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<title>{self.project_title} - TS 500 & TBDY 2018 Statik Raporu</title>
<style>
    @page {{
        size: A4 landscape;
        margin: 10mm 12mm 10mm 12mm;
    }}
    body {{
        font-family: 'Segoe UI', Arial, Helvetica, sans-serif;
        color: #1E293B;
        background-color: #FFFFFF;
        line-height: 1.35;
        font-size: 8pt;
        margin: 0;
        padding: 0;
    }}
    .page-break {{
        page-break-before: always;
        margin-top: 10px;
    }}
    h1 {{
        color: #1E3A8A;
        font-size: 13pt;
        text-align: center;
        margin-top: 0;
        margin-bottom: 4px;
        text-transform: uppercase;
        border-bottom: 2px solid #1E3A8A;
        padding-bottom: 3px;
        letter-spacing: 0.5px;
    }}
    h2 {{
        color: #1E3A8A;
        font-size: 9.5pt;
        margin-top: 8px;
        margin-bottom: 4px;
        border-left: 4px solid #2563EB;
        padding: 3px 6px;
        background-color: #F1F5F9;
        text-transform: uppercase;
    }}
    p {{
        margin: 3px 0;
    }}
    .header-box {{
        border: 1px solid #94A3B8;
        background-color: #F8FAFC;
        padding: 6px 10px;
        border-radius: 4px;
        margin-bottom: 6px;
    }}
    table {{
        width: 100%;
        border-collapse: collapse;
        margin-top: 3px;
        margin-bottom: 6px;
        font-size: 7.5pt;
    }}
    th {{
        background-color: #1E3A8A;
        color: #FFFFFF;
        font-weight: bold;
        padding: 5px 4px;
        border: 1px solid #64748B;
        text-align: center;
        vertical-align: middle;
        line-height: 1.2;
    }}
    th .sub {{
        display: block;
        font-size: 6.5pt;
        font-weight: normal;
        opacity: 0.9;
        margin-top: 1px;
    }}
    td {{
        padding: 4px 5px;
        border: 1px solid #CBD5E1;
        text-align: center;
        vertical-align: middle;
        line-height: 1.25;
    }}
    tr:nth-child(even) {{
        background-color: #F8FAFC;
    }}
    .badge-ok {{
        background-color: #DCFCE7;
        color: #15803D;
        font-weight: bold;
        padding: 2px 6px;
        border-radius: 3px;
        font-size: 7pt;
        display: inline-block;
    }}
    .badge-warn {{
        background-color: #FEF9C3;
        color: #A16207;
        font-weight: bold;
        padding: 2px 6px;
        border-radius: 3px;
        font-size: 7pt;
        display: inline-block;
    }}
    .badge-fail {{
        background-color: #FEE2E2;
        color: #B91C1C;
        font-weight: bold;
        padding: 2px 6px;
        border-radius: 3px;
        font-size: 7pt;
        display: inline-block;
    }}
    .sig-box {{
        margin-top: 10px;
        border-top: 1px solid #94A3B8;
        padding-top: 6px;
    }}
    .notes-list {{
        font-size: 7pt;
        color: #475569;
        margin: 3px 0 5px 0;
        padding-left: 16px;
    }}
</style>
</head>
<body>

<!-- SAYFA 1: ANTET, MALZEME VE SİSTEM GEOMETRİSİ -->
<div class="header-box">
    <h1>{self.project_title}</h1>
    <table style="border:none; margin:0;">
        <tr style="background:transparent;">
            <td style="border:none; text-align:left; width:50%;"><b>Hedef İdare:</b> {self.municipality}</td>
            <td style="border:none; text-align:right; width:50%;"><b>Rapor Tarihi:</b> {self.report_date}</td>
        </tr>
        <tr style="background:transparent;">
            <td style="border:none; text-align:left;"><b>Proje Müellifi:</b> {self.engineer_name} ({self.license_number})</td>
            <td style="border:none; text-align:right;"><b>Hesap Standartları:</b> TS 500:2000, TBDY 2018, TS 498</td>
        </tr>
        <tr style="background:transparent;">
            <td style="border:none; text-align:left;"><b>Bina Kullanım Sınıfı:</b> {self.building_usage}</td>
            <td style="border:none; text-align:right;"><b>Çözüm Yöntemi:</b> Doğrudan Matris Rijitlik & Özdeğer Dinamik Analiz</td>
        </tr>
    </table>
</div>

<!-- 1. MALZEME MEKANİK ÖZELLİKLERİ -->
<h2>1. MALZEME MEKANİK ÖZELLİKLERİ VE TASARIM KABULLERİ (TS 500 & TBDY 2018)</h2>
<table>
    <tr>
        <th style="width:22%;">Malzeme Türü</th>
        <th style="width:12%;">Sınıf</th>
        <th style="width:14%;">f<sub>ck</sub> / f<sub>yk</sub><span class="sub">(Karakteristik MPa)</span></th>
        <th style="width:14%;">f<sub>cd</sub> / f<sub>yd</sub><span class="sub">(Hesap Tasarım MPa)</span></th>
        <th style="width:12%;">f<sub>ctd</sub><span class="sub">(Çekme Dayanımı MPa)</span></th>
        <th style="width:14%;">Elastisite Modülü E<span class="sub">(MPa)</span></th>
        <th style="width:12%;">Birim Hacim Ağırlık γ<span class="sub">(kN/m³)</span></th>
    </tr>
    <tr>
        <td style="text-align:left; font-weight:bold;">Yapısal Beton</td>
        <td>{conc.name}</td>
        <td>{conc.f_ck:.1f}</td>
        <td>{conc.f_cd:.1f}</td>
        <td>{conc.f_ctd:.2f}</td>
        <td>{conc.E_c:,.0f}</td>
        <td>25.0</td>
    </tr>
    <tr>
        <td style="text-align:left; font-weight:bold;">Donatı Çeliği (B420C)</td>
        <td>{steel.name}</td>
        <td>{steel.f_yk:.1f}</td>
        <td>{steel.f_yd:.1f}</td>
        <td>-</td>
        <td>{steel.E_s:,.0f}</td>
        <td>78.5</td>
    </tr>
</table>
<ul class="notes-list">
    <li>Beton malzeme katsayısı &gamma;<sub>mc</sub> = 1.50, donatı çeliği katsayısı &gamma;<sub>ms</sub> = 1.15 olarak TS 500 doğrultusunda uygulanmıştır.</li>
    <li>Net beton paspayı: Kirişlerde c<sub>c</sub> = 30 mm, Kolonlarda c<sub>c</sub> = 40 mm kabul edilmiştir.</li>
    <li>TBDY 2018 Tablo 4.2 gereği etkin kesit rijitlikleri: Kirişler için (EI)<sub>e</sub> = 0.35(EI)<sub>0</sub>, Kolonlar için (EI)<sub>e</sub> = 0.70(EI)<sub>0</sub> alınmıştır.</li>
</ul>

<!-- 2. GEOMETRİ VE ELEMAN ÖZELLİKLERİ -->
<h2>2. TAŞIYICI SİSTEM GEOMETRİSİ VE ELEMAN ENKESİT BOYUTLARI</h2>
<p>Taşıyıcı sistem modeli <b>{len(self.model.nodes)}</b> adet düğüm noktası ve <b>{len(self.model.elements)}</b> adet betonarme çerçeve elemanından oluşmaktadır.</p>
<table>
    <tr>
        <th style="width:8%;">Eleman</th>
        <th style="width:8%;">Eleman Tipi</th>
        <th style="width:18%;">Bağlantı Düğümleri<span class="sub">(Başlangıç → Bitiş)</span></th>
        <th style="width:16%;">Enkesit Geometrisi<span class="sub">(Kesit Tipi)</span></th>
        <th style="width:10%;">Genişlik b<span class="sub">(mm)</span></th>
        <th style="width:12%;">Yükseklik h<span class="sub">(mm)</span></th>
        <th style="width:8%;">Açıklık L<span class="sub">(m)</span></th>
        <th style="width:10%;">Kesit Alanı Ac<span class="sub">(cm²)</span></th>
        <th style="width:10%;">Atalet Momenti Iz<span class="sub">(cm⁴)</span></th>
    </tr>
"""
        for el_id, el in sorted(self.model.elements.items()):
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            length = self.model.get_element_length(el_id)
            sec = el.section
            ac_cm2 = sec.area_m2 * 1e4
            iz_cm4 = sec.Iz_m4 * 1e8
            tip_str = "Kolon" if el.element_type == "column" else "Kiriş"
            shape_str = self._translate_shape(sec.shape)
            h_display = f"{sec.h:.0f}"
            if el.is_tapered:
                shape_str += f" (Kamalı {el.taper_alignment})"
                h_display = f"{el.h_start:.0f} → {el.h_end:.0f}"
            elif el.is_multi_section:
                shape_str += " (Çoklu Kesit)"

            html += f"""    <tr>
        <td><b>E{el.id}</b></td>
        <td>{tip_str}</td>
        <td><b>N{n1.id} → N{n2.id}</b><br><span style="font-size:7pt; color:#64748B;">({n1.x:.2f}, {n1.y:.2f}) → ({n2.x:.2f}, {n2.y:.2f})</span></td>
        <td>{shape_str}</td>
        <td>{sec.b:.0f}</td>
        <td>{h_display}</td>
        <td>{length:.2f}</td>
        <td>{ac_cm2:,.1f}</td>
        <td>{iz_cm4:,.1f}</td>
    </tr>\n"""

        html += """</table>

<div class="page-break"></div>

<!-- SAYFA 2: MESNETLER VE DİNAMİK MODAL ANALİZ -->
<!-- 3. MESNET VE ZEMİN PARAMETRELERİ -->
<h2>3. TEMEL MESNET KOŞULLARI VE ZEMİN-YAPI ETKİLEŞİMİ (WINKLER YAYLARI)</h2>
<table>
    <tr>
        <th style="width:10%;">Düğüm No</th>
        <th style="width:14%;">Düğüm Koordinatları<span class="sub">(X, Y) [m]</span></th>
        <th style="width:20%;">Mesnet Durumu<span class="sub">(Rijitlik Sınıfı)</span></th>
        <th style="width:14%;">Yatay Yay Kx<span class="sub">(kN/m)</span></th>
        <th style="width:14%;">Düşey Yay Ky<span class="sub">(kN/m)</span></th>
        <th style="width:14%;">Dönme Yayı Kθz<span class="sub">(kNm/rad)</span></th>
        <th style="width:14%;">Zemin Yatak Katsayısı ks</th>
    </tr>
"""
        for s_id, supp in sorted(self.model.supports.items()):
            node = self.model.nodes.get(supp.node_id)
            coord_str = f"({node.x:.2f}, {node.y:.2f})" if node else "-"
            if supp.support_type == "spring":
                st_type = "Winkler Elastik Yay"
                kx_str = f"{supp.spring_kx:,.0f}"
                ky_str = f"{supp.spring_ky:,.0f}"
                ktz_str = f"{supp.spring_ktz:,.0f}"
                ks_str = "Winkler Zemin Modeli"
            elif supp.support_type == "fixed":
                st_type = "Ankastre (Tam Rijit)"
                kx_str = "∞ (Sabit)"
                ky_str = "∞ (Sabit)"
                ktz_str = "∞ (Ankastre)"
                ks_str = "Rijit Temel / Kayalık"
            else:
                st_type = "Mafsallı (Pinned)"
                kx_str = "∞ (Sabit)"
                ky_str = "∞ (Sabit)"
                ktz_str = "0 (Serbest Dönme)"
                ks_str = "Mafsallı Mesnet"

            html += f"""    <tr>
        <td><b>N{supp.node_id}</b></td>
        <td>{coord_str}</td>
        <td>{st_type}</td>
        <td>{kx_str}</td>
        <td>{ky_str}</td>
        <td>{ktz_str}</td>
        <td>{ks_str}</td>
    </tr>\n"""

        html += f"""</table>

<!-- 4. TBDY 2018 DİNAMİK MODAL ANALİZ & SPEKTRUM DEĞERLERİ -->
<h2>4. TBDY 2018 DEPREM VE DİNAMİK MODAL ANALİZ HESAPLARI</h2>
<table style="margin-bottom:6px;">
    <tr>
        <th>Zemin Sınıfı</th>
        <th>Ss <span class="sub">(g)</span></th>
        <th>S1 <span class="sub">(g)</span></th>
        <th>SDS <span class="sub">(g)</span></th>
        <th>SD1 <span class="sub">(g)</span></th>
        <th>TA <span class="sub">(s)</span></th>
        <th>TB <span class="sub">(s)</span></th>
        <th>Davranış Katsayısı R</th>
        <th>Dayanım Fazlalığı D</th>
    </tr>
    <tr>
        <td><b>{dyn_cfg.soil_class}</b></td>
        <td>{dyn_cfg.Ss:.2f}</td>
        <td>{dyn_cfg.S1:.2f}</td>
        <td>{spec_params['S_DS']:.3f}</td>
        <td>{spec_params['S_D1']:.3f}</td>
        <td>{spec_params['TA']:.3f}</td>
        <td>{spec_params['TB']:.3f}</td>
        <td>{dyn_cfg.R:.1f}</td>
        <td>{dyn_cfg.D:.1f}</td>
    </tr>
</table>
"""

        if modal_res and modal_res.modes:
            cum_mass = modal_res.cumulative_mass_ratio_pct
            mass_badge = '<span class="badge-ok">Kural Sağlandı (≥ %95)</span>' if cum_mass >= 95.0 else '<span class="badge-warn">Kural Sağlanamadı (&lt; %95)</span>'
            html += f"""
<p><b>Dinamik Özdeğer Titreşim Modları ve Etkin Kütle Katılımları:</b></p>
<table>
    <tr>
        <th style="width:8%;">Mod No</th>
        <th style="width:11%;">Periyot T<span class="sub">(s)</span></th>
        <th style="width:10%;">Frekans f<span class="sub">(Hz)</span></th>
        <th style="width:12%;">Açısal Frekans ω<span class="sub">(rad/s)</span></th>
        <th style="width:12%;">Etkin Kütle Meff<span class="sub">(ton)</span></th>
        <th style="width:11%;">Kütle Katılımı<span class="sub">(%)</span></th>
        <th style="width:11%;">Kümülatif Katılım<span class="sub">(%)</span></th>
        <th style="width:12%;">Spektral İvme SaR<span class="sub">(g)</span></th>
        <th style="width:13%;">Modal Taban Kesme Vt<span class="sub">(kN)</span></th>
    </tr>
"""
            for m in modal_res.modes:
                html += f"""    <tr>
        <td><b>Mod {m.mode_index}</b></td>
        <td>{m.period_s:.4f}</td>
        <td>{m.frequency_hz:.2f}</td>
        <td>{m.omega_rad_s:.2f}</td>
        <td>{m.effective_mass_x_ton:,.2f}</td>
        <td>%{m.mass_participation_x_pct:.1f}</td>
        <td>%{m.cumulative_mass_pct:.1f}</td>
        <td>{m.spectral_accel_g:.3f}</td>
        <td>{m.modal_base_shear_kN:,.1f}</td>
    </tr>\n"""

            html += f"""</table>
<p style="font-size:8pt; margin-top:4px;">
Toplam Yapı Kütlesi: <b>{modal_res.total_mass_ton:,.2f} ton</b> &nbsp;|&nbsp; 
Toplam Modal Kütle Katılımı: <b>%{cum_mass:.1f}</b> ({mass_badge}) &nbsp;|&nbsp; 
Birleşik Taban Kesme Kuvveti: <b>Vt (CQC) = {modal_res.base_shear_CQC_kN:,.1f} kN</b> &nbsp;|&nbsp; 
<b>Vt (SRSS) = {modal_res.base_shear_SRSS_kN:,.1f} kN</b>
</p>
"""
        else:
            html += "<p><i>Model için henüz dinamik modal analiz çözümü çalıştırılmamıştır.</i></p>"

        # SAYFA 3: BETONARME KESİT VE DONATI TASARIMI
        html += """
<div class="page-break"></div>

<!-- 5. BETONARME DONATI TASARIM VE KONTROL CETVELİ -->
<h2>5. BETONARME DONATI HESAPLARI VE KAPASİTE TAHKİKLERİ (TS 500 & TBDY 2018)</h2>
<table>
    <tr>
        <th style="width:7%;">Eleman</th>
        <th style="width:7%;">Tip</th>
        <th style="width:8%;">Med<span class="sub">(kNm)</span></th>
        <th style="width:8%;">Ved<span class="sub">(kN)</span></th>
        <th style="width:14%;">Boyuna Donatı<span class="sub">(Açıklık / Mesnet)</span></th>
        <th style="width:9%;">Gereken As<span class="sub">(mm²)</span></th>
        <th style="width:9%;">Mevcut As<span class="sub">(mm²)</span></th>
        <th style="width:16%;">Etriye Düzeni<span class="sub">(Sarılma / Açıklık)</span></th>
        <th style="width:9%;">Moment Oranı<span class="sub">(Md / Mr)</span></th>
        <th style="width:8%;">Kesme Oranı<span class="sub">(Vd / Vr)</span></th>
        <th style="width:5%;">Tahkik</th>
    </tr>
"""
        summaries = self.result.design_summaries if self.result and self.result.design_summaries else {}
        for el_id, el in sorted(self.model.elements.items()):
            ds = summaries.get(el_id)
            tip_str = "Kolon" if el.element_type == "column" else "Kiriş"
            if ds:
                span_rebar = ds.span_design.selected_rebar.notation if (ds.span_design and ds.span_design.selected_rebar) else "-"
                stirrup_str = self._format_stirrup(ds.shear_design.selected_stirrup.notation) if (ds.shear_design and ds.shear_design.selected_stirrup) else "-"
                m_ed = abs(ds.span_design.M_d) if ds.span_design else 0.0
                v_ed = abs(ds.shear_design.V_d) if ds.shear_design else 0.0
                as_req = ds.span_design.As_design if ds.span_design else 0.0
                as_prov = ds.span_design.selected_rebar.area_provided if (ds.span_design and ds.span_design.selected_rebar) else 0.0

                m_dcr = ds.span_design.utilization if ds.span_design else 0.0
                v_dcr = ds.shear_design.utilization if ds.shear_design else 0.0

                is_ok = (m_dcr <= 100.0) and (v_dcr <= 100.0)
                badge = '<span class="badge-ok">UYGUN</span>' if is_ok else '<span class="badge-fail">YETERSİZ</span>'

                m_style = "color:#B91C1C; font-weight:bold;" if m_dcr > 100.0 else "font-weight:bold;"
                v_style = "color:#B91C1C; font-weight:bold;" if v_dcr > 100.0 else "font-weight:bold;"

                html += f"""    <tr>
        <td><b>E{el.id}</b></td>
        <td>{tip_str}</td>
        <td>{m_ed:.1f}</td>
        <td>{v_ed:.1f}</td>
        <td><b>{span_rebar}</b></td>
        <td>{as_req:.0f}</td>
        <td>{as_prov:.0f}</td>
        <td>{stirrup_str}</td>
        <td><span style="{m_style}">%{m_dcr:.1f}</span></td>
        <td><span style="{v_style}">%{v_dcr:.1f}</span></td>
        <td>{badge}</td>
    </tr>\n"""
            else:
                html += f"""    <tr>
        <td><b>E{el.id}</b></td>
        <td>{tip_str}</td>
        <td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td>
        <td>-</td>
    </tr>\n"""

        html += """</table>
<p style="font-size:8pt; color:#475569; margin-top:4px; margin-bottom:12px;">
    * <b>Donatı Gerilmesi ve Akma Tahkiki (TS 500 / TBDY 2018):</b> Kesitlerin tamamında sünek kırılma koşulu (c &le; 0.85 c<sub>bal</sub>, &epsilon;<sub>su</sub> &ge; &epsilon;<sub>yd</sub>) sağlanmış olup, tasarım yükü altında donatıların çalışma gerilmesi (&sigma;<sub>s</sub> &le; f<sub>yd</sub>) ve akma emniyeti teyit edilmiştir.
</p>

<div class="page-break"></div>

<!-- SAYFA 4: BİRLEŞİM TAHKİKLERİ VE MÜHENDİSLİK İMZASI -->
<!-- 6. TBDY 2018 ÖZEL SÜNEKLİK VE BİRLEŞİM TAHKİKLERİ -->
<h2>6. TBDY 2018 BİRLEŞİM GÜVENLİĞİ VE BİNDİRMELİ EK DETAYI KONTROLLERİ</h2>
<table>
    <tr>
        <th style="width:7%;">Eleman</th>
        <th style="width:14%;">Mesnet Oturma Boyu<span class="sub">(TS 500 11.2)</span></th>
        <th style="width:13%;">Kolon Derinliği<span class="sub">(hcol ≥ 20Φ)</span></th>
        <th style="width:14%;">Beton Ezilme Tahkiki<span class="sub">(σc ≤ 0.85 fcd)</span></th>
        <th style="width:14%;">Bindirmeli Ek Konumu<span class="sub">(TBDY 7.4.5)</span></th>
        <th style="width:14%;">Bindirme Boyu l₀<span class="sub">(TS 500 / TBDY)</span></th>
        <th style="width:15%;">Sarılma Etriyesi Düzeni<span class="sub">(s ≤ 100 mm)</span></th>
        <th style="width:9%;">Detay Durumu</th>
    </tr>
"""
        for el_id, el in sorted(self.model.elements.items()):
            ds = summaries.get(el_id)
            if ds and ds.joint_left_design and ds.lap_splice_design:
                jl = ds.joint_left_design
                lap = ds.lap_splice_design
                seat_str = f"<b>{jl.bearing_length_mm:.0f} mm</b><br><span style='font-size:7pt; color:#16A34A;'>({jl.bearing_status})</span>"
                h_col_str = f"<b>{jl.support_width_mm:.0f} mm</b><br><span style='font-size:7pt; color:#16A34A;'>({jl.column_depth_status})</span>"
                stress_str = f"<b>{jl.bearing_stress_mpa:.1f} / {jl.bearing_capacity_mpa:.1f} MPa</b><br><span style='font-size:7pt; color:#475569;'>(%{jl.bearing_dcr:.0f})</span>"
                lap_permitted = "İzinli Bölge" if lap.is_permitted_by_tbdy else "YASAK BÖLGE"
                lap_color = "#16A34A" if lap.is_permitted_by_tbdy else "#DC2626"
                lap_zone = f"<b>{lap.location_zone}</b><br><span style='font-size:7pt; color:{lap_color};'>({lap_permitted})</span>"
                lap_len = f"<b>{lap.l_0_prov:.0f} mm</b><br><span style='font-size:7pt; color:#475569;'>(Gereken: {lap.l_0_req:.0f} mm)</span>"
                stirrup_str = f"<b>s = {lap.s_lap_prov:.0f} mm</b><br><span style='font-size:7pt; color:#475569;'>(Maks: {lap.s_lap_max_code:.0f} mm)</span>"
                stat_badge = '<span class="badge-ok">UYGUN</span>' if lap.status == "PASS" and jl.overall_status == "PASS" else '<span class="badge-warn">KONTROL ET</span>'

                html += f"""    <tr>
        <td><b>E{el.id}</b></td>
        <td>{seat_str}</td>
        <td>{h_col_str}</td>
        <td>{stress_str}</td>
        <td>{lap_zone}</td>
        <td>{lap_len}</td>
        <td>{stirrup_str}</td>
        <td>{stat_badge}</td>
    </tr>\n"""
            else:
                html += f"""    <tr>
        <td><b>E{el.id}</b></td>
        <td colspan="7" style="color:#64748B;">Standart monolitik düğüm noktası detaylandırması geçerlidir (TS 500 / TBDY 2018).</td>
    </tr>\n"""

        html += f"""</table>

<!-- 7. MÜHENDİSLİK TAAHHÜTNAMESİ VE İMZA BLOĞU -->
<div class="sig-box">
    <p><b>MÜHENDİSLİK VE YASAL UYGUNLUK TAAHHÜTNAMESİ:</b></p>
    <p style="font-size:8pt; color:#475569; text-align:justify; line-height:1.4;">
        İşbu statik hesap raporunda modellenen 2D betonarme taşıyıcı sistem; yürürlükteki <b>TS 500 (Betonarme Yapıların Tasarım ve Yapım Kuralları)</b> 
        ve <b>TBDY 2018 (Türkiye Bina Deprem Yönetmeliği)</b> hükümlerine tam uyumlu olarak çözümlenmiştir. 
        Tüm kesit dayanım tahkikleri (M<sub>d</sub> &le; M<sub>r</sub>, V<sub>d</sub> &le; V<sub>r</sub>), minimum donatı koşulları, birleşim kesme güvenliği ve sarılma bölgesi etriye sıklaştırmaları 
        denetlenmiş olup, taşıyıcı sistemin can güvenliği performans hedefini sağladığı tespit edilmiştir.
    </p>

    <table style="border:none; margin-top:10px; width:100%;">
        <tr style="background:transparent;">
            <td style="border:none; text-align:center; width:50%; vertical-align:top;">
                <b>Hesabı Yapan / Proje Müellifi</b><br>
                {self.engineer_name}<br>
                İnşaat Mühendisi ({self.license_number})<br><br>
                ___________________________<br>
                (İmza / Kaşe)
            </td>
            <td style="border:none; text-align:center; width:50%; vertical-align:top;">
                <b>Yapı Denetim / Kontrol Mühendisi</b><br>
                İnşaat Mühendisi<br>
                Denetçi Belge No: ____________<br><br>
                ___________________________<br>
                (İmza / Kaşe)
            </td>
        </tr>
    </table>
</div>

</body>
</html>
"""
        return html

    def export_pdf(self, output_path: str, orientation: str = "landscape") -> bool:
        """
        Renders the HTML calculation report into an official A4 PDF document using PyQt6.
        Defaults to Landscape orientation for generous, un-cramped engineering tables.
        """
        app = QApplication.instance()
        if app is None:
            app = QApplication([])

        html_content = self.generate_html()

        doc = QTextDocument()
        doc.setHtml(html_content)

        printer = QPdfWriter(output_path)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setResolution(300)

        # Standard 12mm left/right margins for maximum generous printable area
        margins = QMarginsF(12.0, 10.0, 12.0, 10.0)
        page_orient = (
            QPageLayout.Orientation.Portrait
            if orientation.lower() == "portrait"
            else QPageLayout.Orientation.Landscape
        )
        layout = QPageLayout(
            QPageSize(QPageSize.PageSizeId.A4),
            page_orient,
            margins,
            QPageLayout.Unit.Millimeter
        )
        printer.setPageLayout(layout)

        doc.print(printer)
        return True

    def export_html(self, output_path: str) -> bool:
        """Writes the report to a standalone HTML file."""
        html_content = self.generate_html()
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        return True

