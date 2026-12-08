from __future__ import annotations

import json
import unittest

from dryv.engine.contracts.engine import (
    GenerateRequest,
    PlannedArtifact,
    PlannedArtifactTrace,
    PlannedExportMember,
    PlannedGeneratedDependency,
    PlannedPartition,
    PlannedSubject,
    PlannedSymbol,
    PlanResult,
    TextFile,
    ValidateRequest,
)

from dryv.api.contracts.api import API_PROTOCOL_VERSION
from dryv.api.server.protocol import (
    encode_plan_result,
    parse_generation_start_text,
    parse_validate_request,
)


class EngineProtocolTests(unittest.TestCase):
    def test_validate_payload_becomes_canonical_engine_request(self) -> None:
        request = parse_validate_request(
            {
                "contract_version": "dryv.engine/v1alpha1",
                "operation": "validate",
                "request_id": "validate-1",
                "project": {
                    "entrypoint": "dryv.yaml",
                    "workspace": {
                        "files": [
                            {
                                "kind": "text",
                                "path": "dryv.yaml",
                                "content": "version: dryv/v1alpha1\n",
                            }
                        ]
                    },
                },
            }
        )

        self.assertIsInstance(request, ValidateRequest)
        self.assertIsInstance(request.project.workspace.files[0], TextFile)
        self.assertEqual(request.project.entrypoint, "dryv.yaml")

    def test_validate_payload_rejects_workspace_escape(self) -> None:
        with self.assertRaises(ValueError):
            parse_validate_request(
                {
                    "request_id": "validate-1",
                    "project": {
                        "entrypoint": "../dryv.yaml",
                        "workspace": {
                            "files": [
                                {
                                    "kind": "text",
                                    "path": "../dryv.yaml",
                                    "content": "invalid",
                                }
                            ]
                        },
                    },
                }
            )

    def test_generation_start_contains_generate_request(self) -> None:
        raw = json.dumps(
            {
                "type": "generation.start",
                "api_version": API_PROTOCOL_VERSION,
                "request": {
                    "contract_version": "dryv.engine/v1alpha1",
                    "operation": "generate",
                    "request_id": "generate-1",
                    "project": {
                        "entrypoint": "dryv.yaml",
                        "workspace": {
                            "files": [
                                {
                                    "kind": "text",
                                    "path": "dryv.yaml",
                                    "content": "version: dryv/v1alpha1\n",
                                }
                            ]
                        },
                    },
                },
            }
        )

        start = parse_generation_start_text(raw)

        self.assertIsInstance(start.request, GenerateRequest)
        self.assertEqual(start.request.request_id, "generate-1")

    def test_plan_result_encodes_task_02_graph_facts(self) -> None:
        subject = PlannedSubject(subject="schema", ref="#/schemas/User")
        symbol = PlannedSymbol(value="User")
        result = PlanResult(
            request_id="plan-1",
            success=True,
            artifacts=[
                PlannedArtifact(
                    id="artifact:types:model:user",
                    pack="types",
                    pack_key="types",
                    template="model",
                    source="packs/types/templates/{model}/user.py",
                    path="generated/user.py",
                    mode="rendered",
                    renderer="jinja",
                    partition=PlannedPartition(
                        axis="subject",
                        key="#/schemas/User",
                        subject="schema",
                    ),
                    subjects=[subject],
                    symbols=[symbol],
                    dependencies=[
                        PlannedGeneratedDependency(
                            template="dto",
                            consumer=subject,
                            subject=subject,
                            path="generated/user_dto.py",
                            symbols=[PlannedSymbol(value="UserDto")],
                        )
                    ],
                    exports=[
                        PlannedExportMember(
                            template="dto",
                            path="generated/user_dto.py",
                            symbols=[PlannedSymbol(value="UserDto")],
                        )
                    ],
                    trace=PlannedArtifactTrace(
                        pack_activation="types",
                        pack_key="types",
                        template="model",
                        selection="schemas",
                        source="packs/types/templates/{model}/user.py",
                        output_name="user",
                        output_path=["generated"],
                        renderer_extension=".j2",
                    ),
                )
            ],
        )

        payload = json.loads(encode_plan_result(result))
        artifact = payload["artifacts"][0]

        self.assertEqual(artifact["pack_key"], "types")
        self.assertEqual(artifact["partition"]["axis"], "subject")
        self.assertEqual(artifact["subjects"][0]["ref"], "#/schemas/User")
        self.assertEqual(artifact["symbols"][0]["value"], "User")
        self.assertEqual(artifact["dependencies"][0]["template"], "dto")
        self.assertEqual(
            artifact["dependencies"][0]["consumer"]["ref"],
            "#/schemas/User",
        )
        self.assertEqual(artifact["exports"][0]["path"], "generated/user_dto.py")
        self.assertEqual(artifact["trace"]["renderer_extension"], ".j2")


if __name__ == "__main__":
    unittest.main()
