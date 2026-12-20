"""Evidence report generation (CSV, JSON, and privacy-conscious PDF via ReportLab)."""

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.config import get_settings
from app.models.entities import AnalysisJob, NearMissEvent, SimulationRun, VideoUpload


def generate_analysis_json_report(
    job: AnalysisJob,
    video: VideoUpload,
    events: list[NearMissEvent],
    sim_runs: list[SimulationRun],
) -> Path:
    """Export complete analysis & event evidence as JSON."""
    settings = get_settings()
    out_dir = settings.storage_path / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"nearguard_evidence_{job.id}.json"

    payload = {
        "platform": "NearGuard AI — Proactive Near-Miss Detection and Road Safety Intelligence",
        "disclaimer": (
            "Advisory road safety research prototype. Not a certified collision-avoidance or "
            "automatic traffic-control system. Final infrastructure decisions belong to qualified road safety engineers."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "analysis": {
            "id": job.id,
            "video_filename": video.original_filename,
            "source_type": video.source_type,
            "camera_identifier": video.camera_identifier,
            "site_label": video.site_label,
            "duration_seconds": video.duration_seconds,
            "fps": video.fps,
            "model_name": job.model_name,
            "model_version": job.model_version,
            "confidence_threshold": job.confidence_threshold,
            "is_calibrated": job.is_calibrated,
            "risk_thresholds": job.risk_thresholds,
            "detection_counts": job.detection_counts,
            "class_distribution": job.class_distribution,
            "relevant_interactions_count": job.relevant_interactions_count,
            "processing_fps": job.processing_fps,
            "elapsed_seconds": job.elapsed_seconds,
        },
        "events": [
            {
                "id": ev.id,
                "timestamp_sec": ev.timestamp_sec,
                "start_sec": ev.start_sec,
                "end_sec": ev.end_sec,
                "zone_name": ev.zone_name,
                "track_a_id": ev.track_a_id,
                "track_b_id": ev.track_b_id,
                "class_a": ev.class_a,
                "class_b": ev.class_b,
                "interaction_category": ev.interaction_category,
                "ttc_min_sec": ev.ttc_min_sec,
                "pet_sec": ev.pet_sec,
                "overlapping_occupancy": ev.overlapping_occupancy,
                "min_distance_m": ev.min_distance_m,
                "max_speed_kmh": ev.max_speed_kmh,
                "is_calibrated": ev.is_calibrated,
                "risk_level": ev.risk_level,
                "risk_score": ev.risk_score,
                "explanation": ev.explanation,
                "review_status": ev.review_status,
                "corrected_risk_level": ev.corrected_risk_level,
                "reviewer_notes": ev.reviewer_notes,
                "reviewed_by": ev.reviewed_by,
            }
            for ev in events
        ],
        "simulation_runs": [
            {
                "id": sr.id,
                "random_seed": sr.random_seed,
                "status": sr.status,
                "severe_conflicts": sr.severe_conflicts,
                "conflict_rate_per_1000": sr.conflict_rate_per_1000,
                "reduction_vs_baseline_pct": sr.reduction_vs_baseline_pct,
                "note": "Illustrative simulated Digital Twin comparison; not field-measured crash reduction.",
            }
            for sr in sim_runs
        ],
    }
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out_path


def generate_analysis_csv_report(job: AnalysisJob, events: list[NearMissEvent]) -> Path:
    """Export near-miss events table as CSV."""
    settings = get_settings()
    out_dir = settings.storage_path / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"nearguard_events_{job.id}.csv"

    fieldnames = [
        "event_id",
        "analysis_id",
        "timestamp_sec",
        "start_sec",
        "end_sec",
        "zone_name",
        "track_a_id",
        "class_a",
        "track_b_id",
        "class_b",
        "interaction_category",
        "ttc_min_sec",
        "pet_sec",
        "overlapping_occupancy",
        "min_distance_m",
        "max_speed_kmh",
        "is_calibrated",
        "risk_level",
        "risk_score",
        "review_status",
        "corrected_risk_level",
        "reviewer_notes",
        "explanation",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for ev in events:
            writer.writerow(
                {
                    "event_id": ev.id,
                    "analysis_id": ev.analysis_id,
                    "timestamp_sec": ev.timestamp_sec,
                    "start_sec": ev.start_sec,
                    "end_sec": ev.end_sec,
                    "zone_name": ev.zone_name,
                    "track_a_id": ev.track_a_id,
                    "class_a": ev.class_a,
                    "track_b_id": ev.track_b_id,
                    "class_b": ev.class_b,
                    "interaction_category": ev.interaction_category,
                    "ttc_min_sec": ev.ttc_min_sec if ev.ttc_min_sec is not None else "",
                    "pet_sec": ev.pet_sec if ev.pet_sec is not None else "",
                    "overlapping_occupancy": ev.overlapping_occupancy,
                    "min_distance_m": ev.min_distance_m if ev.min_distance_m is not None else "",
                    "max_speed_kmh": ev.max_speed_kmh if ev.max_speed_kmh is not None else "",
                    "is_calibrated": ev.is_calibrated,
                    "risk_level": ev.risk_level,
                    "risk_score": ev.risk_score,
                    "review_status": ev.review_status,
                    "corrected_risk_level": ev.corrected_risk_level or "",
                    "reviewer_notes": ev.reviewer_notes or "",
                    "explanation": ev.explanation,
                }
            )
    return out_path


def generate_analysis_pdf_report(
    job: AnalysisJob,
    video: VideoUpload,
    events: list[NearMissEvent],
    recommendations: list[dict[str, Any]],
) -> Path:
    """Generate a privacy-conscious PDF evidence report for road safety engineers."""
    settings = get_settings()
    out_dir = settings.storage_path / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"nearguard_report_{job.id}.pdf"

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph("NearGuard AI — Road Safety Evidence Report", styles["Title"]))
    story.append(
        Paragraph(
            "Proactive Near-Miss Detection & Safety Digital Twin | Advisory Research Prototype "
            "(IIT Madras Road Safety Hackathon 2027 — Team Hackers)",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))

    meta_rows = [
        ["Analysis ID", job.id, "Video Source", f"{video.original_filename} ({video.source_type})"],
        ["Camera / Site", f"{video.camera_identifier} / {video.site_label or 'Unspecified'}", "Calibration", "Calibrated Ground-Plane" if job.is_calibrated else "Uncalibrated Image-Space"],
        ["Model", f"{job.model_name} ({job.model_version})", "Confidence Threshold", f"{job.confidence_threshold:.2f}"],
        ["Duration / FPS", f"{video.duration_seconds:.2f}s @ {video.fps:.1f} FPS", "Processing Speed", f"{job.processing_fps or 0:.2f} FPS"],
        ["Relevant Interactions", str(job.relevant_interactions_count), "Candidate Events", str(len(events))],
    ]
    meta_table = Table(meta_rows, colWidths=[115, 145, 115, 145])
    meta_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E2E8F0")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#E2E8F0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 12))

    story.append(Paragraph("Privacy & Limitations Notice", styles["Heading3"]))
    story.append(
        Paragraph(
            "Best-effort Haar-cascade face blurring is applied to saved evidence frames where detected; "
            "complete anonymization of all faces and license plates is NOT guaranteed. "
            "Metric TTC, speed, and distances are reported only when valid homography calibration is present. "
            "Final engineering assessment belongs to qualified road safety engineers.",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    story.append(Paragraph("Detected Near-Miss Candidate Events", styles["Heading3"]))
    if not events:
        story.append(Paragraph("No near-miss candidate events were detected under the configured thresholds.", styles["Normal"]))
    else:
        ev_rows = [["Time (s)", "Road Users", "TTC (s)", "PET (s)", "Risk", "Review"]]
        for ev in events[:40]:
            ev_rows.append(
                [
                    f"{ev.timestamp_sec:.2f}",
                    f"{ev.class_a} (#{ev.track_a_id}) vs {ev.class_b} (#{ev.track_b_id})",
                    f"{ev.ttc_min_sec:.2f}" if ev.ttc_min_sec is not None else "N/A",
                    "Overlap" if ev.overlapping_occupancy else (f"{ev.pet_sec:.2f}" if ev.pet_sec is not None else "N/A"),
                    ev.corrected_risk_level or ev.risk_level,
                    ev.review_status,
                ]
            )
        ev_table = Table(ev_rows, colWidths=[50, 210, 50, 55, 75, 80])
        ev_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(ev_table)

    story.append(Spacer(1, 12))
    story.append(Paragraph("Evidence-Linked Engineering Recommendations", styles["Heading3"]))
    for rec in recommendations:
        story.append(Paragraph(f"- <b>{rec['title']}</b>: {rec['rationale']} ({rec['evidence_summary']})", styles["Normal"]))
        story.append(Spacer(1, 4))

    doc.build(story)
    return out_path
