"""注文処理の流れ: 担当ごとの列と、番号付きの手順 (Page.lanes)。日本語のラベルも幅を見積もって折り返す。

Run: uv run python examples/03_order_flow/order_flow.py
"""

from pathlib import Path

import archdiagram as ad

OUT = Path(__file__).with_suffix(".drawio")


def build() -> ad.Diagram:
    d = ad.Diagram()
    p = d.page("order-flow", "注文の流れ")

    title = p.text("title", "ネットショップの注文処理", (0, 0), 700, size=16, bold=True)
    lanes = [
        ad.Column("customer", "顧客", 220, "blue"),
        ad.Column("shop", "ショップ", 220, "green"),
        ad.Column("warehouse", "倉庫", 220, "orange"),
    ]
    steps = [
        ("customer", "商品をカートに入れて注文する"),
        ("shop", "在庫を確かめ、支払いを受け付ける"),
        ("shop", "注文を確定し、確認メールを送る"),
        ("warehouse", "商品を棚から取り出して梱包する"),
        ("warehouse", "発送し、追跡番号を登録する"),
        ("customer", "追跡番号で配送状況を確かめ、商品を受け取る"),
    ]
    box = p.lanes("flow", ad.below(title, 10, align="start"), lanes, steps, edge_kind="flow")
    p.badge(
        "cancel",
        "在庫がない場合は ② で注文を取り消し、顧客に知らせる",
        ad.below(box, 20, align="start"),
        700,
        kind="red",
    )
    return d


def main() -> None:
    build().save(OUT)
    issues = ad.lint(OUT)
    for issue in issues:
        print(issue)
    if any(i.level == "error" for i in issues):
        raise SystemExit(1)
    for png in ad.render(OUT):
        print(png)


if __name__ == "__main__":
    main()
