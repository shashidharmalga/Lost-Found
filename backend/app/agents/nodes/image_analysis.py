import time
import uuid

from sqlalchemy import select

from app.agents.state import ReportWorkflowState
from app.ai.runtime import model_registry
from app.ai.vision.clip_service import InvalidVisualContentError
from app.db.session import SessionLocal
from app.models.agent_audit import AgentEvent
from app.models.enums import ImageProcessingStatus
from app.models.report import ReportImage
from app.services.storage_service import get_storage_service


def image_analysis_node(state: ReportWorkflowState) -> ReportWorkflowState:
    if state.get("fatal_error"):
        return state

    t0 = time.perf_counter()
    report_id = uuid.UUID(state["report_id"])
    agent_run_id = uuid.UUID(state["agent_run_id"])
    storage = get_storage_service()
    results: list[dict] = []
    errors = list(state.get("errors", []))
    partial_failure = bool(state.get("partial_failure", False))

    model_registry.initialize()
    clip = model_registry.clip_service
    yolo = model_registry.yolo_service
    captioner = model_registry.caption_service

    with SessionLocal() as db:
        images = db.scalars(select(ReportImage).where(ReportImage.report_id == report_id)).all()
        if clip is None:
            err = model_registry.load_errors.get("clip") or "CLIP model unavailable"
            for img in images:
                img.processing_status = ImageProcessingStatus.FAILED
                img.error_message = err
            errors.append(f"Image embedding failed: {err}")
            partial_failure = True
        else:
            for img in images:
                try:
                    raw_bytes = storage.read_bytes(img.storage_key)
                    vec = clip.embed_image_bytes(raw_bytes)
                    img.image_embedding = vec
                    img.embedding_model_name = clip.model_name
                    img.embedding_model_version = clip.model_version

                    metadata: dict = {}
                    if yolo is not None:
                        try:
                            metadata["yolo"] = yolo.detect_objects(raw_bytes)
                        except Exception as y_exc:
                            metadata["yolo_error"] = str(y_exc)

                    if captioner is not None:
                        caption = captioner.generate_caption(raw_bytes)
                        if caption:
                            metadata["caption"] = caption

                    img.object_metadata = metadata
                    img.processing_status = ImageProcessingStatus.COMPLETED
                    img.error_message = None
                    results.append(
                        {
                            "image_id": str(img.id),
                            "success": True,
                            "detected_classes": metadata.get("yolo", {}).get("detected_classes", []),
                        }
                    )
                except InvalidVisualContentError as exc:
                    img.processing_status = ImageProcessingStatus.FAILED
                    img.error_message = str(exc)
                    partial_failure = True
                    errors.append(f"Image {img.original_filename}: {exc}")
                    results.append({"image_id": str(img.id), "success": False, "error": str(exc)})
                except Exception as exc:
                    img.processing_status = ImageProcessingStatus.FAILED
                    img.error_message = str(exc)
                    partial_failure = True
                    errors.append(f"Image {img.original_filename} processing error: {exc}")
                    results.append({"image_id": str(img.id), "success": False, "error": str(exc)})

        duration_ms = int((time.perf_counter() - t0) * 1000)
        succeeded = sum(1 for r in results if r.get("success"))
        db.add(
            AgentEvent(
                agent_run_id=agent_run_id,
                node_name="image_analysis",
                event_type="NODE_COMPLETED",
                execution_status="PARTIAL_FAILURE" if partial_failure else "SUCCESS",
                duration_ms=duration_ms,
                safe_metadata={"total_images": len(images), "succeeded": succeeded},
            )
        )
        db.commit()

    return {
        **state,
        "image_results": results,
        "errors": errors,
        "partial_failure": partial_failure,
    }
