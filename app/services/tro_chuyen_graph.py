"""Điều phối một lượt Gemini và các tool dùng chung cho hai luồng chatbot."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.services import gemini_service


@dataclass(frozen=True)
class NguCanhHoiDap:
    system: str
    tools: list[dict[str, Any]]
    chay_tool: Callable[[str, dict[str, Any]], dict[str, Any]]


class TrangThaiHoiDap(TypedDict):
    contents: list[dict[str, Any]]
    vong_tool_con_lai: int
    parts: NotRequired[list[dict[str, Any]]]
    tra_loi: NotRequired[str]


def _goi_gemini(trang_thai: TrangThaiHoiDap, runtime: Runtime[NguCanhHoiDap]) -> dict[str, Any]:
    ngu_canh = runtime.context
    tools = ngu_canh.tools if trang_thai["vong_tool_con_lai"] else None
    return {"parts": gemini_service.chat(ngu_canh.system, trang_thai["contents"], tools)}


def _sau_gemini(trang_thai: TrangThaiHoiDap) -> Literal["chay_tools", "hoan_tat"]:
    if trang_thai["vong_tool_con_lai"] and any("functionCall" in p for p in trang_thai["parts"]):
        return "chay_tools"
    return "hoan_tat"


def _chay_tools(trang_thai: TrangThaiHoiDap, runtime: Runtime[NguCanhHoiDap]) -> dict[str, Any]:
    parts = trang_thai["parts"]
    ket_qua = []
    for part in parts:
        if "functionCall" not in part:
            continue
        goi = part["functionCall"]
        ten = goi["name"]
        ket_qua.append({
            "functionResponse": {"name": ten, "response": runtime.context.chay_tool(ten, goi.get("args") or {})}
        })

    # Gemini cần parts gốc, kể cả thoughtSignature, trước các functionResponse cùng thứ tự.
    return {
        "contents": [*trang_thai["contents"], {"role": "model", "parts": parts}, {"role": "user", "parts": ket_qua}],
        "vong_tool_con_lai": trang_thai["vong_tool_con_lai"] - 1,
    }


def _hoan_tat(trang_thai: TrangThaiHoiDap) -> dict[str, str]:
    text = "".join(p["text"] for p in trang_thai["parts"] if "text" in p and not p.get("thought")).strip()
    return {"tra_loi": text}


_GRAPH = (
    StateGraph(TrangThaiHoiDap, context_schema=NguCanhHoiDap)
    .add_node("goi_gemini", _goi_gemini)
    .add_node("chay_tools", _chay_tools)
    .add_node("hoan_tat", _hoan_tat)
    .add_edge(START, "goi_gemini")
    .add_conditional_edges("goi_gemini", _sau_gemini)
    .add_edge("chay_tools", "goi_gemini")
    .add_edge("hoan_tat", END)
    .compile()
)


def hoi_dap(
    contents: list[dict[str, Any]], ngu_canh: NguCanhHoiDap, max_vong_tool: int, *, langgraph_bat: bool
) -> str:
    trang_thai: TrangThaiHoiDap = {"contents": contents, "vong_tool_con_lai": max_vong_tool}
    if langgraph_bat:
        ket_qua = _GRAPH.invoke(trang_thai, {"recursion_limit": 2 * max_vong_tool + 4}, context=ngu_canh)
        return ket_qua["tra_loi"]

    runtime = Runtime(context=ngu_canh)
    while True:
        trang_thai.update(_goi_gemini(trang_thai, runtime))
        if _sau_gemini(trang_thai) == "hoan_tat":
            return _hoan_tat(trang_thai)["tra_loi"]
        trang_thai.update(_chay_tools(trang_thai, runtime))
