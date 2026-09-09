"""
NVIDIA NIM AI Copilot Integration for Structural Engineering.
Supports streaming responses, automated structural report generation,
vision analysis of sketches, and interactive engineering dialogue.
"""

from __future__ import annotations
import os
import json
import base64
import time
from typing import Generator, List, Dict, Any, Optional, Callable
import requests

from config import (
    DEFAULT_NVIDIA_API_KEY,
    NVIDIA_BASE_URL,
    NVIDIA_CHAT_ENDPOINT,
    AVAILABLE_MODELS,
    DEFAULT_MODEL
)
from core.analyzer import AnalysisResult
from core.frame_model import StructuralModel


class NvidiaCopilot:
    """
    AI Copilot client interfacing with NVIDIA NIM microservices.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = DEFAULT_MODEL,
        base_url: str = NVIDIA_BASE_URL
    ):
        self.api_key = api_key or DEFAULT_NVIDIA_API_KEY
        self.model = model
        self.base_url = base_url
        self.chat_history: List[Dict[str, Any]] = []

    def set_model(self, model: str):
        self.model = model

    def set_api_key(self, api_key: str):
        self.api_key = api_key

    def clear_history(self):
        self.chat_history.clear()

    def _get_headers(self, stream: bool = False) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "text/event-stream" if stream else "application/json",
        }

    def stream_chat(
        self,
        user_message: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.5,
        max_tokens: int = 4096
    ) -> Generator[str, None, None]:
        """
        Streams response tokens from NVIDIA NIM endpoint for a user message.
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        else:
            messages.append({
                "role": "system",
                "content": (
                    "You are a Senior Structural Engineer specializing in Turkish structural "
                    "standards (TS 500:2000 and TBDY 2018). Provide clear, professional, "
                    "academically sound, and practical engineering guidance. Format your responses "
                    "in clean GitHub-flavored Markdown with equations, bullet points, and tables where suitable."
                )
            })

        # Append previous conversation history (up to last 10 messages)
        messages.extend(self.chat_history[-10:])
        messages.append({"role": "user", "content": user_message})

        payload = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }

        # Add reasoning effort only if model is kimi-k3
        if "kimi" in self.model:
            payload["reasoning_effort"] = "high"

        try:
            response = requests.post(
                NVIDIA_CHAT_ENDPOINT,
                headers=self._get_headers(stream=True),
                json=payload,
                stream=True,
                timeout=60
            )

            if response.status_code == 429:
                yield "⚠️ **Rate Limit Notice (429)**: The NVIDIA NIM model quota was reached. Please wait a moment or switch to `meta/llama-3.2-11b-vision-instruct` in the model dropdown."
                return

            if response.status_code != 200:
                err_text = response.text[:400]
                yield f"⚠️ **NVIDIA NIM API Error ({response.status_code})**: {err_text}"
                return

            full_reply_chunks: List[str] = []
            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        data_json = json.loads(data_str)
                        choices = data_json.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                full_reply_chunks.append(content)
                                yield content
                    except json.JSONDecodeError:
                        continue

            full_reply = "".join(full_reply_chunks)
            if full_reply:
                self.chat_history.append({"role": "user", "content": user_message})
                self.chat_history.append({"role": "assistant", "content": full_reply})

        except Exception as ex:
            yield f"⚠️ **Connection Error**: Failed to reach NVIDIA NIM endpoint: {str(ex)}"

    def generate_structural_report(
        self,
        model: StructuralModel,
        analysis_result: AnalysisResult,
        language: str = "Turkish"
    ) -> Generator[str, None, None]:
        """
        Generates a comprehensive engineering report from FEA results and RC design output.
        """
        # Build structured JSON payload of model and results
        members_data = []
        for el_id, des in analysis_result.design_summaries.items():
            el = model.elements[el_id]
            sec_str = f"{des.section.b:.0f}x{des.section.h:.0f} mm"
            multi_sec_info = None
            if des.is_multi_section:
                sec_l = des.get_section_for_zone("left")
                sec_m = des.get_section_for_zone("mid")
                sec_r = des.get_section_for_zone("right")
                sec_str = f"Multi-Section: Left={sec_l.name}, Mid={sec_m.name}, Right={sec_r.name}"
                multi_sec_info = {
                    "left_support_section": sec_l.name,
                    "midspan_section": sec_m.name,
                    "right_support_section": sec_r.name,
                    "zone_ratios": des.zone_ratios,
                }

            members_data.append({
                "element_id": el_id,
                "type": des.element_type,
                "length_m": des.length_m,
                "section": sec_str,
                "is_multi_section": des.is_multi_section,
                "multi_section_detail": multi_sec_info,
                "concrete": des.concrete.name,
                "steel": des.steel.name,
                "internal_forces": {
                    "N_d_kN": des.N_d,
                    "M_span_kNm": des.M_span,
                    "M_left_kNm": des.M_left,
                    "M_right_kNm": des.M_right,
                    "V_max_kN": des.V_max,
                },
                "reinforcement_design": {
                    "top_left_rebar": des.left_support_design.selected_rebar.notation if des.left_support_design.selected_rebar else "None",
                    "top_left_As_req": des.left_support_design.As_design,
                    "bottom_span_rebar": des.span_design.selected_rebar.notation if des.span_design.selected_rebar else "None",
                    "bottom_span_As_req": des.span_design.As_design,
                    "top_right_rebar": des.right_support_design.selected_rebar.notation if des.right_support_design.selected_rebar else "None",
                    "top_right_As_req": des.right_support_design.As_design,
                    "stirrup_detailing": des.shear_design.selected_stirrup.notation if des.shear_design.selected_stirrup else "None",
                    "confinement_length_mm": des.shear_design.l_conf,
                    "shear_crushing_limit_Vmax_kN": des.shear_design.V_max,
                },
                "status": des.overall_status,
                "governing_notes": des.governing_notes,
            })

        summary_payload = {
            "project_name": "2D Reinforced Concrete Frame Structural Audit",
            "codes": ["TS 500 (2000)", "TBDY 2018"],
            "total_nodes": len(model.nodes),
            "total_members": len(model.elements),
            "total_supports": len(model.supports),
            "critical_members": members_data,
        }

        lang_instruction = (
            "Write the entire structural engineering report in Turkish."
            if language.lower() == "turkish"
            else "Write the report in English."
        )

        prompt = f"""
{lang_instruction}

You are acting as an expert Senior Structural Engineer (Lead Consultant for TS 500 and TBDY 2018).
Analyze the following computational finite element analysis and deterministic RC design dataset:

```json
{json.dumps(summary_payload, indent=2)}
```

Please generate a professional, structured Engineering Executive Summary & Technical Audit containing:
1. **Executive Overview (Yönetici Özeti)**:
   - Structural geometry adequacy, total elements, critical loading conditions.
2. **Critical Members & Failure Diagnosis (Kritik Elemanlar ve Riskler)**:
   - Identify any elements with status 'FAIL', 'SECTION_TOO_SMALL', or 'OVER_REINFORCED'.
   - Detail whether high shear force V_d approaches or exceeds V_max = 0.22 * f_cd * b_w * d.
   - Highlight high axial load ratios on columns (Nd / (Ac * fck) <= 0.40 per TBDY 2018).
3. **Seismic Detailing & Confinement Assessment (TBDY 2018 Deprem Detayları)**:
   - Confinement zones (2h for beams, max(l_n/6, b_max, 500 mm) for columns).
   - Stirrup spacing adequacy (s <= min(h/4, 8*Phi_min, 150 mm)).
4. **Actionable Recommendations & Section Optimization (Mühendislik Önerileri)**:
   - Should beam or column cross-sections be enlarged?
   - Should concrete class be upgraded (e.g. from C25 to C30/C35)?
   - Constructability comments (rebar congestion, clear spacing).

Maintain an authoritative, precise, structural engineering tone.
"""
        yield from self.stream_chat(user_message=prompt)

    def analyze_sketch_image(
        self,
        image_path: str,
        user_prompt: Optional[str] = None
    ) -> Generator[str, None, None]:
        """
        Submits an image of a structural frame sketch or floor plan to NVIDIA Vision NIM.
        """
        if not os.path.exists(image_path):
            yield f"⚠️ Error: Image file not found at `{image_path}`"
            return

        with open(image_path, "rb") as f:
            b64_img = base64.b64encode(f.read()).decode("utf-8")

        # Determine mime type
        ext = os.path.splitext(image_path)[1].lower()
        mime_type = "image/png" if ext == ".png" else "image/jpeg"

        prompt_text = user_prompt or (
            "Analyze this structural frame sketch or drawing. "
            "Identify the approximate number of bays, stories, column positions, "
            "beam lines, support types, and suggest 2D coordinates (X, Y in meters) "
            "to model this frame in our 2D analysis software."
        )

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt_text},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{b64_img}"
                        }
                    }
                ]
            }
        ]

        # Use vision-capable model
        vision_model = "meta/llama-3.2-11b-vision-instruct"
        payload = {
            "model": vision_model,
            "messages": messages,
            "max_tokens": 2048,
            "stream": True,
        }

        try:
            response = requests.post(
                NVIDIA_CHAT_ENDPOINT,
                headers=self._get_headers(stream=True),
                json=payload,
                stream=True,
                timeout=90
            )

            if response.status_code != 200:
                yield f"⚠️ NVIDIA Vision Error ({response.status_code}): {response.text[:300]}"
                return

            for line in response.iter_lines(decode_unicode=True):
                if not line:
                    continue
                if line.startswith("data: "):
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        data_json = json.loads(data_str)
                        choices = data_json.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        continue
        except Exception as ex:
            yield f"⚠️ Vision processing error: {str(ex)}"
