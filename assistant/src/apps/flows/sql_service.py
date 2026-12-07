import uuid
from datetime import datetime

from sql_services.models import (
    Session,
    FlowStageModel,
    FlowTransitionModel,
    ThreadFlowStateModel,
    MessageModel,
)


def add_stage(assistant_id: str, data: dict) -> dict:
    with Session() as session:
        try:
            if data.get("is_initial"):
                session.query(FlowStageModel).filter_by(
                    assistant_id=assistant_id, is_initial=True
                ).update({"is_initial": False})
            stage = FlowStageModel(
                stage_id=f"stage_{uuid.uuid4()}",
                assistant_id=assistant_id,
                name=data["name"],
                prompt=data["prompt"],
                tools=data.get("tools") or [],
                is_initial=data.get("is_initial", False),
                created_at=int(datetime.now().timestamp()),
            )
            session.add(stage)
            session.commit()
            return stage.to_dict()
        except Exception as e:
            session.rollback()
            raise e


def get_stage(stage_id: str) -> dict | None:
    with Session() as session:
        stage = session.query(FlowStageModel).filter_by(stage_id=stage_id).first()
        return stage.to_dict() if stage else None


def get_stages_for_assistant(assistant_id: str) -> list[dict]:
    with Session() as session:
        stages = session.query(FlowStageModel).filter_by(assistant_id=assistant_id).all()
        return [stage.to_dict() for stage in stages]


def get_initial_stage(assistant_id: str) -> dict | None:
    with Session() as session:
        stage = session.query(FlowStageModel).filter_by(
            assistant_id=assistant_id, is_initial=True
        ).first()
        return stage.to_dict() if stage else None


def update_stage(stage_id: str, data: dict) -> dict | None:
    with Session() as session:
        try:
            stage = session.query(FlowStageModel).filter_by(stage_id=stage_id).first()
            if not stage:
                return None
            if data.get("is_initial"):
                session.query(FlowStageModel).filter_by(
                    assistant_id=stage.assistant_id, is_initial=True
                ).update({"is_initial": False})
            for field in ("name", "prompt", "tools", "is_initial"):
                if field in data:
                    setattr(stage, field, data[field])
            session.commit()
            return stage.to_dict()
        except Exception as e:
            session.rollback()
            raise e


def delete_stage(stage_id: str) -> bool:
    with Session() as session:
        try:
            stage = session.query(FlowStageModel).filter_by(stage_id=stage_id).first()
            if not stage:
                return False
            session.query(FlowTransitionModel).filter(
                (FlowTransitionModel.from_stage_id == stage_id)
                | (FlowTransitionModel.to_stage_id == stage_id)
            ).delete()
            session.query(ThreadFlowStateModel).filter_by(stage_id=stage_id).delete()
            session.delete(stage)
            session.commit()
            return True
        except Exception as e:
            session.rollback()
            raise e


def add_transition(from_stage_id: str, data: dict) -> dict:
    with Session() as session:
        try:
            transition = FlowTransitionModel(
                transition_id=f"trans_{uuid.uuid4()}",
                from_stage_id=from_stage_id,
                to_stage_id=data["to_stage_id"],
                condition=data["condition"],
                priority=data.get("priority", 0),
            )
            session.add(transition)
            session.commit()
            return transition.to_dict()
        except Exception as e:
            session.rollback()
            raise e


def get_transition(transition_id: str) -> dict | None:
    with Session() as session:
        transition = session.query(FlowTransitionModel).filter_by(transition_id=transition_id).first()
        return transition.to_dict() if transition else None


def get_transitions_for_stage(from_stage_id: str) -> list[dict]:
    with Session() as session:
        transitions = (
            session.query(FlowTransitionModel)
            .filter_by(from_stage_id=from_stage_id)
            .order_by(FlowTransitionModel.priority)
            .all()
        )
        return [transition.to_dict() for transition in transitions]


def update_transition(transition_id: str, data: dict) -> dict | None:
    with Session() as session:
        try:
            transition = session.query(FlowTransitionModel).filter_by(transition_id=transition_id).first()
            if not transition:
                return None
            for field in ("to_stage_id", "condition", "priority"):
                if field in data:
                    setattr(transition, field, data[field])
            session.commit()
            return transition.to_dict()
        except Exception as e:
            session.rollback()
            raise e


def delete_transition(transition_id: str) -> bool:
    with Session() as session:
        try:
            deleted = session.query(FlowTransitionModel).filter_by(transition_id=transition_id).delete()
            session.commit()
            return bool(deleted)
        except Exception as e:
            session.rollback()
            raise e


def get_thread_stage_id(thread_id: str) -> str | None:
    with Session() as session:
        state = session.query(ThreadFlowStateModel).filter_by(thread_id=thread_id).first()
        return state.stage_id if state else None


def set_thread_stage(thread_id: str, stage_id: str) -> None:
    with Session() as session:
        try:
            state = session.query(ThreadFlowStateModel).filter_by(thread_id=thread_id).first()
            if state:
                state.stage_id = stage_id
                state.updated_at = int(datetime.now().timestamp())
            else:
                session.add(ThreadFlowStateModel(
                    thread_id=thread_id,
                    stage_id=stage_id,
                    updated_at=int(datetime.now().timestamp()),
                ))
            session.commit()
        except Exception as e:
            session.rollback()
            raise e


def get_chat_history(thread_id: str, limit: int = 20) -> list[dict]:
    """Last user/assistant messages of the thread, oldest first."""
    with Session() as session:
        messages = (
            session.query(MessageModel)
            .filter(
                MessageModel.thread_id == thread_id,
                MessageModel.role.in_(["user", "assistant"]),
            )
            .order_by(MessageModel.created_at.desc())
            .limit(limit)
            .all()
        )
        return [{"role": m.role, "content": m.content} for m in reversed(messages)]
