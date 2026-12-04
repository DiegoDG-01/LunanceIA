from pydantic import BaseModel, ConfigDict


class BriefPreferenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # True: generar el brief de este usuario en el horario del servidor.
    generation_enabled: bool
