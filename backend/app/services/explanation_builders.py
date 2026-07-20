import hashlib
import json
from typing import Any

from backend.app.domain.explanations import ExplanationLanguage, FarmStatusLabel
from backend.app.domain.tasks import AssistantTaskRecord


def field_value(value: Any) -> Any:
    return getattr(value, "value", value)


def evidence_hash(context: dict[str, Any]) -> str:
    payload = json.dumps(context, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def four_sentence_limit(text: str) -> str:
    sentences = [part.strip() for part in text.replace("\n", " ").split(". ") if part.strip()]
    if len(sentences) <= 4:
        return text.strip()
    limited = ". ".join(sentences[:4]).strip()
    return limited if limited.endswith(".") else f"{limited}."


class FarmOpinionBuilder:
    def build(
        self,
        language: ExplanationLanguage,
        analysis: Any,
        tasks: list[AssistantTaskRecord],
    ) -> dict[str, Any]:
        open_tasks = [task for task in tasks if field_value(task.status) == "open"]
        urgent_tasks = [task for task in open_tasks if field_value(task.priority) == "urgent"]
        summary = analysis.summary

        if summary is None:
            return {
                "status_label": FarmStatusLabel.data_incomplete,
                "main_bottleneck": None,
                "next_action": (
                    "CSV-Daten importieren, damit Regeln den Betriebsstatus berechnen koennen."
                    if language == ExplanationLanguage.de
                    else "Import CSV data so the rules can calculate farm status."
                ),
                "confidence_note": (
                    "Niedrige Sicherheit, weil noch keine deterministische Analyse vorliegt."
                    if language == ExplanationLanguage.de
                    else "Low confidence because no deterministic analysis is available yet."
                ),
                "evidence_points": [],
            }

        status_label = FarmStatusLabel.stable
        if summary.urgent_cows >= 5 or len(urgent_tasks) >= 3:
            status_label = FarmStatusLabel.high_workload_today
        elif summary.urgent_cows > 0 or urgent_tasks:
            status_label = FarmStatusLabel.needs_attention
        elif summary.review_cows > 0 or open_tasks:
            status_label = FarmStatusLabel.stable
        elif summary.cows_analyzed > 0:
            status_label = FarmStatusLabel.good

        bottleneck = analysis.bottleneck.rule_id if analysis.bottleneck else None
        next_action = self._next_action(language, summary, open_tasks, urgent_tasks)
        evidence_points = self._evidence_points(language, summary, open_tasks, bottleneck)
        confidence_note = (
            "Mittlere Sicherheit: basiert auf importierten Milchleistungsdaten; Behandlung, Traechtigkeit und taegliche Sensordaten fehlen."
            if language == ExplanationLanguage.de
            else "Medium confidence: based on imported milk-recording data; treatment, pregnancy, and daily sensor context are missing."
        )
        return {
            "status_label": status_label,
            "main_bottleneck": bottleneck,
            "next_action": next_action,
            "confidence_note": confidence_note,
            "evidence_points": evidence_points,
        }

    @staticmethod
    def _next_action(
        language: ExplanationLanguage,
        summary: Any,
        open_tasks: list[AssistantTaskRecord],
        urgent_tasks: list[AssistantTaskRecord],
    ) -> str:
        if urgent_tasks:
            return urgent_tasks[0].title
        if open_tasks:
            return open_tasks[0].title
        if summary.urgent_cows:
            return (
                "Zuerst dringende Kuehe mit Nachweisen pruefen."
                if language == ExplanationLanguage.de
                else "Review urgent cows with evidence first."
            )
        if summary.review_cows:
            return (
                "Review-Kuehe pruefen und nur bei neuen Nachweisen handeln."
                if language == ExplanationLanguage.de
                else "Review cows and act only where evidence supports it."
            )
        return "Weiter beobachten und neue Importdaten pruefen." if language == ExplanationLanguage.de else "Keep monitoring and review the next import."

    @staticmethod
    def _evidence_points(
        language: ExplanationLanguage,
        summary: Any,
        open_tasks: list[AssistantTaskRecord],
        bottleneck: str | None,
    ) -> list[str]:
        evidence_points = [
            (
                f"{summary.cows_analyzed} Kuehe analysiert"
                if language == ExplanationLanguage.de
                else f"{summary.cows_analyzed} cows analyzed"
            ),
            (
                f"{summary.urgent_cows} dringende Kuehe"
                if language == ExplanationLanguage.de
                else f"{summary.urgent_cows} urgent cows"
            ),
            (
                f"{len(open_tasks)} offene Aufgaben"
                if language == ExplanationLanguage.de
                else f"{len(open_tasks)} open tasks"
            ),
        ]
        if bottleneck:
            evidence_points.append(
                f"Hauptengpass: {bottleneck}" if language == ExplanationLanguage.de else f"Main bottleneck: {bottleneck}"
            )
        if summary.average_estimated_daily_margin is not None:
            evidence_points.append(
                (
                    f"Durchschnittliche geschaetzte Tagesmarge: {summary.average_estimated_daily_margin:.2f}"
                    if language == ExplanationLanguage.de
                    else f"Average estimated daily margin: {summary.average_estimated_daily_margin:.2f}"
                )
            )
        return evidence_points


class FallbackExplanationBuilder:
    def briefing(
        self,
        language: ExplanationLanguage,
        analysis: Any,
        tasks: list[AssistantTaskRecord],
    ) -> str:
        open_tasks = [task for task in tasks if field_value(task.status) == "open"][:3]
        bottleneck_title = analysis.bottleneck.rule_id if analysis.bottleneck else None
        top_task_titles = ", ".join(task.title for task in open_tasks) if open_tasks else None
        if language == ExplanationLanguage.de:
            return self._briefing_de(analysis, bottleneck_title, top_task_titles)
        return self._briefing_en(analysis, bottleneck_title, top_task_titles)

    @staticmethod
    def task(language: ExplanationLanguage, task: AssistantTaskRecord) -> str:
        evidence = task.evidence or task.reason or "current evidence"
        action = task.recommended_action or "Review this task."
        if language == ExplanationLanguage.de:
            return (
                f"Diese Aufgabe wurde aus einem deterministischen Befund erzeugt. "
                f"Grundlage ist {evidence}. {action} "
                "Das ist eine vorsichtige Erklaerung und keine klinische Diagnose."
            )
        return (
            f"This task was created from a deterministic finding. "
            f"It is based on {evidence}. {action} "
            "This is a cautious explanation, not a clinical diagnosis."
        )

    @staticmethod
    def cow_summary(
        language: ExplanationLanguage,
        cow_id: str,
        metric: Any,
        findings: list[Any],
        tasks: list[AssistantTaskRecord],
    ) -> str:
        actual = metric.actual_milk_kg
        expected = metric.expected_milk_kg
        gap = metric.milk_gap_kg
        margin = metric.estimated_daily_margin
        confidence = metric.confidence_level
        lead_finding = findings[0].rule_id if findings else None
        action = tasks[0].recommended_action if tasks and tasks[0].recommended_action else "Review the cow evidence before acting."

        if language == ExplanationLanguage.de:
            margin_text = (
                "verliert aktuell Geld"
                if margin is not None and margin < 0
                else "verdient aktuell Geld"
                if margin is not None
                else "hat keine berechenbare geschaetzte Tagesmarge"
            )
            return (
                f"Kuh {cow_id} liegt bei {actual} kg Ist-Milch gegen {expected} kg Soll-Milch, mit einer Milchluecke von {gap} kg. "
                f"Auf Basis der geschaetzten Tagesmarge von {margin} EUR/Tag {margin_text}. "
                f"Der wichtigste deterministische Nachweis ist {lead_finding or 'kein aktueller Befund'} mit {confidence} Sicherheit. "
                f"Naechste Aktion: {action}"
            )

        margin_text = (
            "is currently losing money"
            if margin is not None and margin < 0
            else "is currently making money"
            if margin is not None
            else "does not have a calculable estimated daily margin"
        )
        return (
            f"Cow {cow_id} has {actual} kg actual milk versus {expected} kg expected milk, with a milk gap of {gap} kg. "
            f"Based on estimated daily margin of {margin} EUR/day, this cow {margin_text}. "
            f"The main deterministic evidence is {lead_finding or 'no current finding'} with {confidence} confidence. "
            f"Next action: {action}"
        )

    @staticmethod
    def _briefing_de(analysis: Any, bottleneck_title: str | None, top_task_titles: str | None) -> str:
        if analysis.summary is None:
            return "Noch keine deterministische Analyse verfuegbar. Importiere CSV-Daten, damit Regeln Befunde und Aufgaben erzeugen koennen."
        parts = []
        if analysis.summary.urgent_cows >= 5:
            parts.append("Der Betrieb hat heute eine hohe Arbeitslast.")
        elif analysis.summary.urgent_cows:
            parts.append("Der Betrieb braucht heute Aufmerksamkeit.")
        else:
            parts.append("Der Betrieb wirkt nach den aktuellen Regeln stabil.")
        if bottleneck_title:
            parts.append(f"Der Hauptengpass ist derzeit {bottleneck_title}.")
        if top_task_titles:
            parts.append(f"Die wichtigsten naechsten Schritte sind: {top_task_titles}.")
        if analysis.summary.urgent_cows:
            parts.append(f"{analysis.summary.urgent_cows} Kuehe brauchen sofort Aufmerksamkeit.")
        parts.append("Diese Zusammenfassung basiert nur auf deterministischen Regeln und den aktuellen Nachweisen.")
        return " ".join(parts)

    @staticmethod
    def _briefing_en(analysis: Any, bottleneck_title: str | None, top_task_titles: str | None) -> str:
        if analysis.summary is None:
            return "No deterministic analysis is available yet. Import CSV data so the rules engine can produce findings and tasks."
        parts = []
        if analysis.summary.urgent_cows >= 5:
            parts.append("The farm has a high workload today.")
        elif analysis.summary.urgent_cows:
            parts.append("The farm needs attention today.")
        else:
            parts.append("The farm looks stable based on the current rules.")
        if bottleneck_title:
            parts.append(f"The main bottleneck right now is {bottleneck_title}.")
        if top_task_titles:
            parts.append(f"The next actions are: {top_task_titles}.")
        if analysis.summary.urgent_cows:
            parts.append(f"{analysis.summary.urgent_cows} cows need immediate attention.")
        parts.append("This briefing is based only on deterministic rules and the current evidence.")
        return " ".join(parts)
