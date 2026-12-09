"""Проверки сворачиваемого представления отчётов и справки измерений."""

import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6 import QtCore, QtGui, QtTest, QtWidgets
from test_analysis_presentation import bundle, report

from app.analyzers.diagnostic_tree import build_diagnostic_tree
from app.analyzers.runtime_analysis import analyze_runtime
from app.services.analysis_presentation import MARKER, present_report
from app.ui.theme import apply_theme
from app.ui.widgets.analysis_report import (
    EXPLAIN_WARNING,
    AnalysisReportView,
    ReportSection,
    ReportSql,
    metric_info,
)
from app.ui.widgets.sql_highlighter import SYNTAX_COLORS


def measured_report():
    payload = bundle("SELECT DISTINCT id FROM orders ORDER BY id")
    payload.update(
        mode="explain_analyze",
        explain={"analyze": True},
        started_at="2026-11-13T09:00:00+00:00",
        finished_at="2026-11-13T09:00:01.200000+00:00",
        plan_summary=dict(
            node_type="Sort", total_cost=1200.5, plan_rows=8000, plan_width=8, estimated_bytes=64000
        ),
        runtime_analysis=dict(
            status="measured",
            execution_time_ms=42.125,
            planning_time_ms=0.4,
            node_observations=[
                dict(
                    node_type="Sort",
                    path="Plan",
                    actual_rows_per_loop=8000,
                    actual_loops=1,
                    approximate_total_output_rows=8000,
                    actual_total_time_ms_per_loop=41.0,
                    plan_rows=8000,
                    runtime_counters={"Shared Hit Blocks": 60, "Temp Read Blocks": 12},
                    sort_method="external merge",
                    sort_space_type="Disk",
                    sort_space_used_kb=256,
                    worker_details=[{"Worker Number": 0, "Actual Rows": 4000}],
                )
            ],
            limitations=["Счётчики включают дочерние операции."],
        ),
    )
    payload["diagnostic_tree"] = build_diagnostic_tree(payload)
    details = (
        "EXPLAIN ANALYZE: SELECT выполнен.\nSQL:\n"
        + payload["sql"]
        + "\nСВОДКА ПЛАНА\nКорневой узел: Sort\n"
        "ПРОВЕРКА AP02/AP03 ПО ПЛАНУ\nНет конструкций.\n"
        "ПРОВЕРКА ОБЪЁМА И ЛИШНЕЙ РАБОТЫ\nНет конструкций.\n"
        "ПРОВЕРКА OR И NOT IN\nНет конструкций.\n"
        "ПРОВЕРКА DISTINCT, СОРТИРОВОК, HAVING, CTE, ОКОН И JOIN\n"
        "AP06: DISTINCT\n  Нужна проверка уникальности.\n"
        "AP07: ORDER BY id\n  Отдельная сортировка в плане.\n"
        "СОБРАННЫЙ КОНТЕКСТ\nМетаданные получены.\n"
    )
    return details + MARKER + json.dumps(payload, ensure_ascii=False), payload


class ReportBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        font_file = "C:/Windows/Fonts/segoeui.ttf"
        if os.path.exists(font_file):
            QtGui.QFontDatabase.addApplicationFont(font_file)
        cls.app.setFont(QtGui.QFont("Segoe UI", 10))

    def setUp(self):
        self.view = AnalysisReportView()
        self.view.resize(360, 700)

    def tearDown(self):
        self.view.close()
        self.view.deleteLater()
        self.app.processEvents()

    def test_brief_shows_timings_and_all_finding_titles(self):
        text, payload = measured_report()
        presentation = present_report(text)
        self.view.show_brief(presentation, payload)
        self.view.show()
        self.app.processEvents()
        self.assertEqual(self.view.sections, [])
        findings = self.view.findChildren(ReportSection, "briefFinding")
        self.assertEqual(len(findings), len(presentation["all_findings"]))
        self.assertTrue(all(finding.body.isHidden() for finding in findings))
        metrics = self.view.findChild(QtWidgets.QLabel, "briefMetrics").text()
        self.assertIn("42.125", metrics)
        self.assertIn("1 200", metrics)
        self.assertIsNotNone(self.view.findChild(QtWidgets.QFrame, "briefCause"))
        self.assertLessEqual(self.view.widget().height(), self.view.viewport().height())

    def test_sort_and_having_observations_use_separate_neutral_cards(self):
        payload = bundle(
            "SELECT status, COUNT(*) FROM flights GROUP BY status HAVING COUNT(*) > 5 "
            "ORDER BY status",
            [
                dict(
                    rule_id="AP07",
                    status="sort_input_observed",
                    order_by_keys=["status"],
                    plan_nodes=[{"input_nodes": [{"plan_rows": 20}]}],
                ),
                dict(
                    rule_id="AP09",
                    status="having_predicates_checked",
                    predicates=[dict(
                        expression="COUNT(*) > 5",
                        depends_on_aggregate=True,
                        predicate_plan_location="after_aggregation",
                    )],
                ),
            ],
        )
        presentation = present_report(report(payload))
        self.view.show_brief(presentation, payload)
        cards = self.view.findChildren(QtWidgets.QFrame, "briefObservation")
        self.assertEqual(len(cards), 2)
        self.assertTrue(all(card.body.isHidden() for card in cards))
        cards[0].toggle.click()
        self.assertFalse(cards[0].body.isHidden())
        findings = self.view.findChildren(QtWidgets.QFrame, "briefFinding")
        self.assertFalse(any(
            card.findChild(QtWidgets.QLabel, "reportTitle").text().startswith(
                ("Сортировка", "Фильтрация после группировки")
            )
            for card in findings
        ))
        titles = [card.findChild(QtWidgets.QLabel, "reportTitle").text() for card in cards]
        self.assertEqual(titles, ["AP07 · Сортировка", "AP09 · HAVING"])

    def test_other_observations_can_be_expanded_and_collapsed(self):
        payload = bundle(
            "SELECT id FROM users",
            [dict(rule_id="AP14", status="window_pass_observed")],
        )
        self.view.show_brief(present_report(report(payload)), payload)
        card = self.view.findChild(ReportSection, "briefObservation")
        self.assertEqual(card.title_label.text(), "AP14 · Оконные функции")
        self.assertTrue(card.body.isHidden())
        card.toggle.click()
        self.assertFalse(card.body.isHidden())
        card.toggle.click()
        self.assertTrue(card.body.isHidden())

    def test_three_findings_fit_default_result_pane(self):
        text, payload = measured_report()
        presentation = present_report(text)
        presentation["all_findings"].append(
            dict(presentation["all_findings"][0], title="Additional finding")
        )
        original_style = self.app.styleSheet()
        original_palette = self.app.palette()
        try:
            apply_theme(self.app, "light")
            self.view.resize(579, 437)
            self.view.show_brief(presentation, payload)
            self.view.show()
            self.app.processEvents()
            self.assertEqual(self.view.horizontalScrollBar().maximum(), 0)
            self.assertGreaterEqual(
                self.view.findChild(QtWidgets.QFrame, "briefFinding")
                .findChild(QtWidgets.QLabel, "reportTitle")
                .font()
                .pointSize(),
                12,
            )
            payload["runtime_analysis"]["status"] = "not_measured"
            self.view.show_brief(presentation, payload)
            self.app.processEvents()
            self.assertEqual(self.view.horizontalScrollBar().maximum(), 0)
            self.assertEqual(self.view.layout.itemAt(0).widget().objectName(), "reportWarning")
        finally:
            self.app.setStyleSheet(original_style)
            self.app.setPalette(original_palette)

    def test_many_findings_are_listed_without_opening_each_one(self):
        text, payload = measured_report()
        presentation = present_report(text)
        for index in range(3):
            presentation["all_findings"].append(
                dict(presentation["all_findings"][0], title=f"Additional finding {index + 1}")
            )
        self.view.show_brief(presentation, payload)
        findings = self.view.findChildren(ReportSection, "briefFinding")
        self.assertEqual(len(findings), 5)
        self.assertTrue(all(finding.body.isHidden() for finding in findings))

    def test_details_preserve_data_and_nested_checks(self):
        text, payload = measured_report()
        self.view.show_details(present_report(text), payload)
        self.assertEqual(len(self.view.sections), 8)
        labels = [w.text() for w in self.view.findChildren(QtWidgets.QLabel)]
        self.assertIn("external merge", labels)
        self.assertIn("Shared Hit Blocks / Общие блоки: в кэше", labels)
        self.assertIn("Workers / Параллельные работники", labels)
        titles = [w.toggle.text() for w in self.view.findChildren(ReportSection)]
        self.assertIn("Удаление повторов DISTINCT", titles)
        self.assertIn("Сортировка", titles)
        self.assertIn("EXPLAIN ANALYZE", self.view.toPlainText())

    def test_brief_finding_opens_details_and_advice_card(self):
        text, payload = measured_report()
        self.view.show_brief(present_report(text), payload)
        self.view.show()
        self.app.processEvents()
        finding = self.view.findChild(ReportSection, "briefFinding")
        self.assertTrue(finding.body.isHidden())
        QtTest.QTest.mouseClick(finding.title_label, QtCore.Qt.MouseButton.LeftButton)
        self.assertFalse(finding.body.isHidden())
        advice = finding.findChild(QtWidgets.QFrame, "briefAdvice")
        self.assertIsNotNone(advice)
        self.assertTrue(advice.isVisibleTo(self.view))
        self.assertIsNotNone(advice.findChild(QtWidgets.QLabel, "briefAdviceTitle"))
        finding.toggle.click()
        self.assertTrue(finding.body.isHidden())

    def test_cause_is_below_antipatterns_at_all_pane_widths(self):
        text, payload = measured_report()
        self.view.show_brief(present_report(text), payload)
        self.view.resize(579, 437)
        self.view.show()
        self.app.processEvents()
        problems = self.view.findChild(QtWidgets.QFrame, "briefProblems")
        cause = self.view.findChild(QtWidgets.QFrame, "briefCause")
        self.assertIn(
            "Причина замедления", [label.text() for label in cause.findChildren(QtWidgets.QLabel)]
        )
        self.assertLessEqual(cause.x(), problems.x())
        self.assertGreaterEqual(cause.y(), problems.y() + problems.height())
        self.view.resize(360, 700)
        self.app.processEvents()
        self.assertLessEqual(cause.x(), problems.x())
        self.assertGreaterEqual(cause.y(), problems.y() + problems.height())
        self.assertLessEqual(self.view.widget().width(), self.view.viewport().width())

    def test_metric_explanation_remains_available_in_details(self):
        text, payload = measured_report()
        self.view.show_details(present_report(text), payload)
        button = next(
            w
            for w in self.view.findChildren(QtWidgets.QToolButton)
            if w.objectName() == "metricInfo" and "Execution Time" in w.toolTip()
        )
        with patch.object(QtWidgets.QMessageBox, "information") as dialog:
            button.click()
        self.assertIn("Execution Time", dialog.call_args.args[2])
        self.assertTrue(metric_info("total_cost")[1])

    def test_explain_does_not_invent_timings_and_old_text_stays_readable(self):
        payload = bundle()
        self.view.show_brief(present_report(report(payload)), payload)
        warning = self.view.layout.itemAt(0).widget()
        self.assertIn(EXPLAIN_WARNING, [w.text() for w in warning.findChildren(QtWidgets.QLabel)])
        self.assertIsNone(
            self.view.layout.itemAt(1).widget().findChild(QtWidgets.QLabel, "briefMetrics")
        )
        self.view.setPlainText("Old report <script>")
        self.assertEqual(self.view.toPlainText(), "Old report <script>")
        self.view.clear()
        self.assertEqual(self.view.toPlainText(), "")
        self.assertEqual(len(self.view.sections), 0)

    def test_long_headers_fit_narrow_report(self):
        text, payload = measured_report()
        self.view.show_details(present_report(text), payload)
        self.view.show()
        self.app.processEvents()
        self.assertLessEqual(self.view.widget().width(), self.view.viewport().width())
        for section in self.view.sections:
            self.assertLessEqual(section.width(), self.view.viewport().width())

    def test_unknown_findings_keep_their_status(self):
        text, payload = measured_report()
        self.view.show_brief(present_report(text), payload)
        insufficient = [
            row
            for row in self.view.findChildren(QtWidgets.QFrame, "briefFinding")
            if row.property("tone") == "insufficient"
        ]
        self.assertTrue(insufficient)
        for row in insufficient:
            self.assertTrue(row.body.isHidden())
            self.assertIn("Недостаточно данных", row.toggle.text())

    def test_explain_warning_precedes_brief(self):
        payload = bundle()
        self.view.show_brief(present_report(report(payload)), payload)
        self.assertEqual(self.view.layout.itemAt(0).widget().objectName(), "reportWarning")
        self.assertEqual(self.view.layout.itemAt(1).widget().objectName(), "briefPanel")
        text, payload = measured_report()
        self.view.show_brief(present_report(text), payload)
        self.assertEqual(self.view.layout.itemAt(0).widget().objectName(), "briefPanel")

    def test_like_and_application_results_are_under_sql_checks(self):
        text, payload = measured_report()
        lines = [
            "LIKE/ILIKE с начальным %: 1; неизвестный шаблон/ESCAPE: 0.",
            "N+1: недостаточно данных — требуется трасса операции приложения.",
        ]
        text = text.replace(
            "ПРОВЕРКА AP02/AP03 ПО ПЛАНУ",
            "КОНСТРУКЦИИ ДЛЯ ПРОВЕРКИ\n" + "\n".join(lines) + "\nПРОВЕРКА AP02/AP03 ПО ПЛАНУ",
        )
        self.view.show_details(present_report(text), payload)
        constructs = self.view.sections[4]
        for line in lines:
            self.assertTrue(any(line in w.text() for w in constructs.findChildren(QtWidgets.QLabel)))

    def test_execution_limitations_are_in_corresponding_metric_dialogs(self):
        text, payload = measured_report()
        limitations = analyze_runtime({}, measured=False)["limitations"]
        payload["runtime_analysis"]["limitations"] = limitations
        node = payload["runtime_analysis"]["node_observations"][0]
        node.update(row_comparison_status="not_comparable", temporary_io_observed=True)
        self.view.show_details(present_report(report(payload)), payload)
        runtime = self.view.sections[3]
        labels = [w.text() for w in runtime.findChildren(QtWidgets.QLabel)]
        for note in limitations:
            self.assertFalse(any(note in text for text in labels))
        expected = {
            "Execution Time /": limitations[0],
            "Actual Rows /": limitations[1],
            "Shared Hit Blocks /": limitations[2],
            "Temp Read Blocks /": limitations[3],
            "Row Comparison Status /": limitations[4],
        }
        for prefix, note in expected.items():
            button = next(
                w
                for w in runtime.findChildren(QtWidgets.QToolButton)
                if w.accessibleName().startswith("О показателе: " + prefix)
            )
            with patch.object(QtWidgets.QMessageBox, "information") as dialog:
                button.click()
            self.assertIn(note, dialog.call_args.args[2])

    def test_summary_and_tree_question_buttons_explain_actual_mode(self):
        for measured in (False, True):
            if measured:
                text, payload = measured_report()
            else:
                payload = bundle()
                text = report(payload)
            self.view.show_details(present_report(text), payload)
            summary, tree = self.view.sections[1:3]
            for section in (summary, tree):
                question = next(
                    w for w in section.findChildren(QtWidgets.QToolButton) if w.text() == "?"
                )
                with patch.object(QtWidgets.QMessageBox, "information") as dialog:
                    question.click()
                explanation = dialog.call_args.args[2]
                if measured:
                    self.assertNotIn("Измеренного времени нет", explanation)
                    self.assertNotIn("Фактическое время выполнения не измерялось", explanation)
                elif section is summary:
                    self.assertIn("Оценочный план без ANALYZE", explanation)
                    self.assertIn("кандидаты для проверки", explanation)
                else:
                    self.assertIn("Приоритет — порядок проверки", explanation)
                    self.assertIn("Измеренного времени нет", explanation)
            titles = [s.toggle.text() for s in tree.findChildren(ReportSection)]
            self.assertIn("Объём и лишняя работа", titles)
            self.assertIn("Обращения приложения", titles)
            self.assertIn("Что проверять дальше", titles)

    def test_sql_is_read_only_highlighted_and_preserves_literals(self):
        payload = bundle("SELECT '<b>literal</b>' AS name, -- комментарий\n42 AS answer")
        self.view.show_details(present_report(report(payload)), payload)
        sql = self.view.findChild(ReportSql)
        self.assertEqual(sql.toPlainText(), payload["sql"])
        self.assertTrue(sql.isReadOnly())
        sql.highlighter.rehighlight()
        ranges = sql.document().firstBlock().layout().formats()
        keyword = next(span for span in ranges if span.start == 0)
        self.assertEqual(keyword.length, 6)
        self.assertEqual(
            keyword.format.foreground().color(),
            sql.highlighter.formats["keyword"].foreground().color(),
        )
        try:
            apply_theme(self.app, "light")
            self.app.processEvents()
            self.assertEqual(
                sql.highlighter.formats["keyword"].foreground().color(),
                QtGui.QColor(SYNTAX_COLORS["light"]["keyword"]),
            )
        finally:
            apply_theme(self.app, "dark")
