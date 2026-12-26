"""File-level Gerber metadata must survive name changes without altering artwork."""

import json

from client.mcp_schema import AVAILABLE_TOOLS
from client.mcp_server import handle_tool_call
from client.synthesizer import synthesize_from_prompt


def test_mcp_file_attributes_preserve_legacy_artwork():
    design = synthesize_from_prompt("STM32F103 USB-C LDO CAN")
    args = {"modules": design["modules"], "netlist": design["netlist"], "autoroute": False}

    def export(**options):
        result = handle_tool_call("export_gerber_bundle", {**args, **options})
        assert not result.get("isError"), result
        return json.loads(result["content"][0]["text"])

    legacy = export()
    tagged = export(x2_attributes=True)
    functions = {
        "gm1": "Profile,NP",
        "gtl": "Copper,L1,Top",
        "gbl": "Copper,L2,Bot",
        "gts": "Soldermask,Top",
        "gbs": "Soldermask,Bot",
        "gto": "Legend,Top",
        "gtp": "Paste,Top",
        "gbp": "Paste,Bot",
    }
    assert legacy == export(x2_attributes=False)
    assert tagged.keys() == legacy.keys()
    assert tagged["board.drl"] == legacy["board.drl"]
    for name, content in tagged.items():
        if name == "board.drl":
            continue
        suffix = name.split(".")[-1]
        polarity = "Negative" if suffix in {"gts", "gbs"} else "Positive"
        attrs = f"%TF.FileFunction,{functions[suffix]}*%\n%TF.FilePolarity,{polarity}*%\n"
        assert content.count(attrs) == 1, name
        # Unpopulated paste layers can legitimately have no apertures.
        assert content.index(attrs) < content.index("%FSLAX")
        assert content.replace(attrs, "") == legacy[name]


def test_x2_requires_boolean_opt_in():
    tool = next(t for t in AVAILABLE_TOOLS if t["name"] == "export_gerber_bundle")
    assert tool["inputSchema"]["properties"]["x2_attributes"]["default"] is False
    result = handle_tool_call("export_gerber_bundle", {
        "modules": {}, "netlist": {}, "autoroute": False, "x2_attributes": "false",
    })
    assert result.get("isError") and "x2_attributes" in result["content"][0]["text"]


def test_metric_drills_declare_numeric_format():
    from client.excellon_exporter import export_excellon_drill

    lines = export_excellon_drill({}, [], board_width_mm=75, board_height_mm=55).splitlines()
    assert "METRIC,TZ,000.000" in lines[:lines.index("%")]
    assert lines.index("G90") < lines.index("%")
    assert "X071500Y051500" in lines
