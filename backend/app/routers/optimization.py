"""
Optimization & Intelligence API router.

Endpoints:
  POST /api/recommendations/resource-type     — Smart Resource Recommender (Feature 1)
  POST /api/optimization/assess               — Provisioning Assessment (Stage 1)
  GET  /api/optimization/assess/questions     — Get assessment questions for a resource config
  POST /api/optimization/reuse-check          — Reuse Analyzer (Stage 2)
  GET  /api/optimization/cleanup-recommendations — Cleanup candidates (Stage 3)
  PATCH /api/optimization/cleanup/{id}        — Mark cleanup record as actioned/dismissed
  GET  /api/optimization/migration-suggestions — Migration suggestions (Stage 4)
  PATCH /api/optimization/migration/{id}      — Update migration suggestion status
  POST /api/analyze/resource-group            — Resource Group Analyzer (Feature 3)
  POST /api/terraform/parse-tfvars            — Parse .tfvars file → form data (Feature 5d)
  POST /api/terraform/verify-determinism      — Verify two configs are identical (Feature 6)
  GET  /api/naming/preview                    — Preview auto-generated names (Feature 4)
  POST /api/naming/validate                   — Validate a user-provided name
"""
import logging
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.services.resource_recommender import recommend_resource_type
from app.services.provisioning_assessor import get_assessment_questions, assess_sizing
from app.services.reuse_analyzer import check_reuse_opportunities
from app.services.cleanup_analyzer import scan_for_cleanup_candidates, persist_candidates
from app.services.migration_advisor import analyse_all_active_deployments
from app.services.resource_group_analyzer import analyze_resource_group
from app.services.tfvars_parser import tfvars_parser
from app.services.terraform_generator import verify_determinism
from app.services.naming_engine import naming_engine
from app.services.schema_engine import schema_engine

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["optimization"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ─────────────────────────────────────────────────────────────────────────────
# Feature 1 — Smart Resource Recommender
# ─────────────────────────────────────────────────────────────────────────────

class RecommendRequest(BaseModel):
    workload_type: str          # always-on | occasional | scheduled-batch | burst-traffic
    expected_users: str         # 1-10 | 10-50 | 50-200 | 200+
    stateless: bool = True
    requested_resource: str = "virtual_machine"
    vm_size: Optional[str] = "Standard_B2s"


@router.post("/recommendations/resource-type")
def get_resource_recommendation(req: RecommendRequest):
    """
    Analyse workload characteristics and recommend the best Azure resource type.
    Returns recommendation card data including estimated cost difference.
    """
    result = recommend_resource_type(
        workload_type=req.workload_type,
        expected_users_bucket=req.expected_users,
        stateless=req.stateless,
        requested_resource=req.requested_resource,
        vm_size=req.vm_size,
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Feature 2, Stage 1 — Provisioning Assessment
# ─────────────────────────────────────────────────────────────────────────────

class AssessmentQuestionsRequest(BaseModel):
    form_data: dict     # the current form state


@router.post("/optimization/assess/questions")
def get_provisioning_questions(req: AssessmentQuestionsRequest):
    """Generate targeted assessment questions for the given resource configuration."""
    questions = get_assessment_questions(req.form_data)
    return {"questions": questions}


class AssessmentRequest(BaseModel):
    form_data: dict
    assessment_answers: dict[str, str]   # {"q1": "answer", "q2": "answer", ...}
    request_id: Optional[str] = None


@router.post("/optimization/assess")
def run_provisioning_assessment(req: AssessmentRequest, db: Session = Depends(get_db)):
    """
    Analyse Q&A answers and return a sizing verdict.
    Optionally persists the assessment result to the DB if request_id is provided.
    """
    result = assess_sizing(req.form_data, req.assessment_answers)

    if req.request_id:
        from app.models.optimization import OptimizationAssessment
        rec = OptimizationAssessment(
            request_id=req.request_id,
            stage="provisioning",
            recommendations=result,
            estimated_saving=result.get("cost_saving", 0),
        )
        db.add(rec)
        db.commit()

    return result


# ─────────────────────────────────────────────────────────────────────────────
# Feature 2, Stage 2 — Reuse Check
# ─────────────────────────────────────────────────────────────────────────────

class ReuseCheckRequest(BaseModel):
    resource_type: str
    resource_config: dict
    subscription_id: Optional[str] = None
    resource_group: Optional[str] = None
    request_id: Optional[str] = None


@router.post("/optimization/reuse-check")
def run_reuse_check(req: ReuseCheckRequest, db: Session = Depends(get_db)):
    """
    Scan Azure subscription for existing resources that could be reused.
    Returns a list of reuse opportunities with estimated savings.
    """
    opportunities = check_reuse_opportunities(
        resource_type=req.resource_type,
        resource_config=req.resource_config,
        subscription_id=req.subscription_id,
        resource_group=req.resource_group,
    )

    # Persist suggestions to DB
    if req.request_id and opportunities:
        from app.models.optimization import ReuseSuggestion
        for opp in opportunities:
            db.add(ReuseSuggestion(
                request_id=req.request_id,
                existing_resource_id=opp.get("existing_resource_id"),
                existing_resource_name=opp.get("existing_resource_name"),
                resource_type=opp.get("resource_type"),
                suggestion=opp.get("suggestion"),
                saving=opp.get("estimated_saving"),
            ))
        db.commit()

    return {"opportunities": opportunities, "count": len(opportunities)}


# ─────────────────────────────────────────────────────────────────────────────
# Feature 2, Stage 3 — Cleanup Recommendations
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/optimization/cleanup-recommendations")
def get_cleanup_recommendations(db: Session = Depends(get_db)):
    """
    Return all pending cleanup recommendations from the database.
    Triggers a fresh Azure scan if the table is empty.
    """
    from app.models.optimization import CleanupRecommendation
    records = db.query(CleanupRecommendation).filter_by(status="pending").all()

    if not records:
        # Trigger a scan and persist results
        try:
            candidates = scan_for_cleanup_candidates()
            if candidates:
                persist_candidates(candidates, db)
                records = db.query(CleanupRecommendation).filter_by(status="pending").all()
        except Exception as e:
            logger.warning(f"On-demand cleanup scan failed: {e}")

    total_waste = sum(r.estimated_monthly_waste or 0 for r in records)
    return {
        "recommendations": [
            {
                "id":                      r.id,
                "resource_name":           r.resource_name,
                "resource_type":           r.resource_type,
                "reason":                  r.reason,
                "idle_days":               r.idle_days,
                "cpu_avg_percent":         r.cpu_avg_percent,
                "estimated_monthly_waste": r.estimated_monthly_waste,
                "resource_group":          r.resource_group,
                "status":                  r.status,
                "created_at":              r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ],
        "total_estimated_monthly_waste": round(total_waste, 2),
        "count": len(records),
    }


@router.patch("/optimization/cleanup/{cleanup_id}")
def update_cleanup_status(
    cleanup_id: str,
    status: str,
    db: Session = Depends(get_db),
):
    """Mark a cleanup recommendation as actioned or dismissed."""
    from app.models.optimization import CleanupRecommendation
    rec = db.query(CleanupRecommendation).filter_by(id=cleanup_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Cleanup recommendation not found")
    if status not in ("actioned", "dismissed"):
        raise HTTPException(status_code=400, detail="Status must be 'actioned' or 'dismissed'")
    rec.status = status
    db.commit()
    return {"id": cleanup_id, "status": status}


# ─────────────────────────────────────────────────────────────────────────────
# Feature 2, Stage 4 — Migration Suggestions
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/optimization/migration-suggestions")
def get_migration_suggestions(
    deployment_id: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """
    Return all pending migration suggestions.
    Optionally filter by deployment_id.
    If no suggestions exist, run the advisor on all active deployments.
    """
    from app.models.optimization import MigrationSuggestion
    query = db.query(MigrationSuggestion).filter_by(status="pending")
    if deployment_id:
        query = query.filter_by(deployment_id=deployment_id)
    records = query.all()

    if not records and not deployment_id:
        try:
            analyse_all_active_deployments(db)
            records = db.query(MigrationSuggestion).filter_by(status="pending").all()
        except Exception as e:
            logger.warning(f"On-demand migration analysis failed: {e}")

    total_saving = sum(r.estimated_monthly_saving or 0 for r in records)
    return {
        "suggestions": [
            {
                "id":                       r.id,
                "deployment_id":            r.deployment_id,
                "current_resource":         r.current_resource,
                "current_cost_monthly":     r.current_cost_monthly,
                "suggested_resource":       r.suggested_resource,
                "suggested_cost_monthly":   r.suggested_cost_monthly,
                "reason":                   r.reason,
                "effort_level":             r.effort_level,
                "estimated_monthly_saving": r.estimated_monthly_saving,
                "migration_steps":          r.migration_steps,
                "status":                   r.status,
                "created_at":              r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ],
        "total_estimated_monthly_saving": round(total_saving, 2),
        "count": len(records),
    }


@router.patch("/optimization/migration/{suggestion_id}")
def update_migration_status(
    suggestion_id: str,
    status: str,
    db: Session = Depends(get_db),
):
    """Update a migration suggestion status (actioned/dismissed)."""
    from app.models.optimization import MigrationSuggestion
    rec = db.query(MigrationSuggestion).filter_by(id=suggestion_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Migration suggestion not found")
    if status not in ("actioned", "dismissed"):
        raise HTTPException(status_code=400, detail="Status must be 'actioned' or 'dismissed'")
    rec.status = status
    db.commit()
    return {"id": suggestion_id, "status": status}


# ─────────────────────────────────────────────────────────────────────────────
# Feature 3 — Resource Group Analyzer
# ─────────────────────────────────────────────────────────────────────────────

class AnalyzeRGRequest(BaseModel):
    resource_group_name: str
    subscription_id: Optional[str] = None


@router.post("/analyze/resource-group")
def analyze_rg(req: AnalyzeRGRequest):
    """
    Scan an Azure Resource Group and return a full resource map
    with inferred purposes, CPU metrics, cost estimates, and optimization hints.
    """
    result = analyze_resource_group(
        resource_group_name=req.resource_group_name,
        subscription_id=req.subscription_id,
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Feature 4 — Naming Preview & Validation
# ─────────────────────────────────────────────────────────────────────────────

class NamingPreviewRequest(BaseModel):
    project_name: str
    environment: str
    region: str
    vm_enabled: bool = False
    storage_enabled: bool = False
    vnet_enabled: bool = False
    pe_enabled: bool = False


@router.post("/naming/preview")
def preview_names(req: NamingPreviewRequest, db: Session = Depends(get_db)):
    """
    Preview all auto-generated resource names for a planned deployment.
    Returns a name map with collision check.
    """
    names = naming_engine.name_map_from_form(
        project_name=req.project_name,
        environment=req.environment,
        region=req.region,
        vm_enabled=req.vm_enabled,
        storage_enabled=req.storage_enabled,
        vnet_enabled=req.vnet_enabled,
        pe_enabled=req.pe_enabled,
        db=db,
    )
    return {"names": names}


class ValidateNameRequest(BaseModel):
    name: str
    resource_type: str


@router.post("/naming/validate")
def validate_name(req: ValidateNameRequest):
    """Validate a user-provided resource name against Azure naming rules."""
    result = naming_engine.validate_name(req.name, req.resource_type)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Feature 5d — Parse .tfvars file → form data
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/terraform/parse-tfvars")
async def parse_tfvars_upload(file: UploadFile = File(...)):
    """
    Accept a .tfvars or .tf file upload and return pre-filled form data.
    The response matches the CloudForge CreateRequestSchema.
    """
    content = await file.read()
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded text")

    tfvars = tfvars_parser.parse_tfvars_file(text)
    form_data = tfvars_parser.map_to_form_data(tfvars)
    return {"form_data": form_data, "raw_tfvars": tfvars}


# ─────────────────────────────────────────────────────────────────────────────
# Feature 6 — Determinism Verifier
# ─────────────────────────────────────────────────────────────────────────────

class DeterminismRequest(BaseModel):
    tfvars_a: dict
    tfvars_b: dict


@router.post("/terraform/verify-determinism")
def check_determinism(req: DeterminismRequest):
    """
    Verify that two tfvars dicts produce identical Terraform output.
    Returns whether they are identical and, if not, which keys differ.
    """
    result = verify_determinism(req.tfvars_a, req.tfvars_b)
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Feature 5a — Terraform Provider Schema Engine
# ─────────────────────────────────────────────────────────────────────────────

@router.get("/terraform/schema/{resource_type}")
def get_terraform_schema(resource_type: str):
    """
    Return the Terraform attribute schema for the given AzureRM resource type.
    Used by the form to know what variables are available and their types.

    Example: GET /api/terraform/schema/azurerm_virtual_machine
    """
    schema = schema_engine.get_resource_schema(resource_type)
    if not schema:
        raise HTTPException(
            status_code=404,
            detail=f"No schema found for resource type: {resource_type}"
        )
    return {
        "resource_type": resource_type,
        "attributes":    schema,
        "attribute_count": len(schema),
    }


class GenerateVariablesRequest(BaseModel):
    resource_type: str
    selected_attributes: Optional[list[str]] = None


@router.post("/terraform/generate-variables")
def generate_variables_tf(req: GenerateVariablesRequest):
    """
    Generate a variables.tf file for the specified AzureRM resource type.
    Only includes attributes in selected_attributes (if provided),
    or all attributes from the schema.  Output is deterministic and alphabetically sorted.

    Feature 5a + Feature 6 compliance.
    """
    variables_tf = schema_engine.generate_variables_tf(
        resource_type=req.resource_type,
        selected_attributes=req.selected_attributes,
    )
    return {
        "resource_type":  req.resource_type,
        "variables_tf":   variables_tf,
        "line_count":     variables_tf.count("\n"),
    }

