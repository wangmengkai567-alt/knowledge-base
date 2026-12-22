"""Offline regression tests for knowledge base ownership and document registration."""

import asyncio
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from internal.biz.chunk import ChunkBiz
from internal.biz.document import DocumentBiz
from internal.biz.embedding import EmbeddingBiz
from internal.biz.entity import Document
from internal.biz.ingestion import IngestionBiz
from internal.biz.knowledge_base import KnowledgeBaseBiz
from internal.biz.retrieval import RetrievalBiz
from internal.conf.config import ServerConfig, SessionConfig
from internal.data.answer_runs import LocalAnswerRunStore
from internal.data.chunk.sqlalchemy import SQLAlchemyChunkRepo
from internal.data.chunker.recursive import RecursiveCharacterChunker
from internal.data.document.sqlalchemy import SQLAlchemyDocumentRepo
from internal.data.embedding.memory import MemoryEmbedding
from internal.data.keyword.bm25 import BM25KeywordStore
from internal.data.knowledge_base.sqlalchemy import SQLAlchemyKnowledgeBaseRepo
from internal.data.model_settings import AccountModelStore
from internal.data.models import Base
from internal.data.parser.text import TextParser
from internal.data.retriever.hybrid import HybridRetriever
from internal.data.storage.local import LocalFileStorageRepo
from internal.data.vector_store.memory import InMemoryVectorStore
from internal.server.http import HTTPServer
from internal.service.chunk import ChunkService
from internal.service.document import DocumentService
from internal.service.knowledge_base import KnowledgeBaseService
from internal.service.rag import RAGService
from internal.service.retrieval import RetrievalService
from pkg.errors.base import APIError
from pkg.errors.codes import ErrorCode


BASES = "/api/v1/knowledge/bases"
ALICE = {"Authorization": "Bearer alice"}
BOB = {"Authorization": "Bearer bob"}
BODY = b"Project Aurora uses a blue notebook."


class KnowledgeBaseLifecycleTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp_dir = Path(self.enterContext(TemporaryDirectory()))
        self.uploads = temp_dir / "uploads"
        engine = create_async_engine(f"sqlite+aiosqlite:///{(temp_dir / 'test.db').as_posix()}")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        self.sessions = async_sessionmaker(engine, expire_on_commit=False)
        self.documents = SQLAlchemyDocumentRepo(self.sessions)
        self.kbs = SQLAlchemyKnowledgeBaseRepo(self.sessions)
        self.chunks = SQLAlchemyChunkRepo(self.sessions)
        self.files = LocalFileStorageRepo(str(self.uploads))
        self.vectors = InMemoryVectorStore()
        self.keywords = BM25KeywordStore()
        provider = MemoryEmbedding()
        embeddings = EmbeddingBiz(
            self.chunks, provider, self.vectors, self.documents, keyword_store=self.keywords,
        )
        chunk_biz = ChunkBiz(self.chunks, RecursiveCharacterChunker(), embeddings.delete_embeddings)
        self.ingestion = IngestionBiz(self.documents, self.chunks, chunk_biz, embeddings, lambda _: TextParser())
        accounts = AccountModelStore(self.sessions, str(self.uploads))
        self.document_biz = DocumentBiz(
            self.documents, self.files, self.ingestion, chunk_biz.delete_chunks,
            kb_repo=self.kbs, account_mutation=accounts.mutation,
        )
        self.kb_biz = KnowledgeBaseBiz(self.kbs, self.documents, self.document_biz)
        retrieval = RetrievalBiz(provider, HybridRetriever(self.vectors, self.keywords), self.chunks, self.documents)
        session = AsyncMock()
        session.verify_access_token.side_effect = lambda token, _: {"alice": 1, "bob": 2}.get(token)
        rag = RAGService(None, LocalAnswerRunStore(temp_dir / "answer-runs"))
        self.account_rag = AsyncMock(side_effect=AssertionError("unauthorized request reached the model"))
        server = HTTPServer(
            ServerConfig(), None, session, SessionConfig(),
            document_service=DocumentService(self.document_biz),
            knowledge_base_service=KnowledgeBaseService(self.kb_biz),
            chunk_service=ChunkService(chunk_biz, self.document_biz),
            retrieval_service=RetrievalService(retrieval),
            rag_service=rag,
            account_rag=self.account_rag,
        )
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.create()), base_url="http://testserver",
        ))

    async def create_kb(self, headers, name):
        response = await self.client.post(BASES, headers=headers, json={"name": name})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    async def assert_not_found(self, method, path, headers, reason, **kwargs):
        response = await self.client.request(method, path, headers=headers, **kwargs)
        self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(response.json()["reason"], reason)

    async def test_new_accounts_start_empty_and_explicitly_create_their_first_base(self):
        for headers in (ALICE, BOB):
            response = await self.client.get(BASES, headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["knowledge_bases"], [])

        alice_id = await self.create_kb(ALICE, "Alice notes")
        bob_id = await self.create_kb(BOB, "Bob notes")
        for headers, kb_id in ((ALICE, alice_id), (BOB, bob_id)):
            response = await self.client.get(BASES, headers=headers)
            self.assertEqual([kb["id"] for kb in response.json()["knowledge_bases"]], [kb_id])
            self.assertEqual((await self.client.get(f"{BASES}/{kb_id}", headers=headers)).status_code, 200)

    async def test_orphaned_document_does_not_create_a_catalog_entry_or_grant_access(self):
        orphan_id = 99
        doc = await self.documents.create(Document(
            None, orphan_id, 1, "legacy.txt", "legacy.txt", len(BODY), "text/plain",
        ))
        alice_id = await self.create_kb(ALICE, "Alice notes")
        for headers in (ALICE, BOB):
            with self.subTest(headers=headers):
                await self.assert_not_found("GET", f"{BASES}/{orphan_id}", headers, "KNOWLEDGE_BASE_NOT_FOUND")
                await self.assert_not_found(
                    "GET", f"{BASES}/{orphan_id}/documents/{doc.id}", headers, "KNOWLEDGE_BASE_NOT_FOUND",
                )
                catalog = await self.client.get(BASES, headers=headers)
                expected_ids = [alice_id] if headers == ALICE else []
                self.assertEqual([kb["id"] for kb in catalog.json()["knowledge_bases"]], expected_ids)
        self.assertIsNone(await self.kbs.get_by_id(orphan_id))

    async def test_other_accounts_cannot_access_documents_or_extend_the_question_scope(self):
        alice_id = await self.create_kb(ALICE, "Alice notes")
        bob_id = await self.create_kb(BOB, "Bob notes")
        alice_path, bob_path = f"{BASES}/{alice_id}", f"{BASES}/{bob_id}"
        upload = await self.client.post(
            f"{alice_path}/documents", headers=ALICE, files={"file": ("aurora.txt", BODY)},
        )
        self.assertEqual(upload.status_code, 201, upload.text)
        doc_id = upload.json()["id"]
        self.assertEqual((await self.client.get(f"{alice_path}/documents/{doc_id}", headers=ALICE)).status_code, 200)
        results = await self.client.post(f"{alice_path}/retrieve", headers=ALICE, json={"query": "Aurora"})
        self.assertEqual(results.status_code, 200, results.text)
        self.assertEqual([hit["document_id"] for hit in results.json()["results"]], [doc_id])

        for path in (alice_path, f"{alice_path}/documents", f"{alice_path}/documents/{doc_id}"):
            await self.assert_not_found("GET", path, BOB, "KNOWLEDGE_BASE_NOT_FOUND")
        await self.assert_not_found("GET", f"{bob_path}/documents/{doc_id}", BOB, "DOCUMENT_NOT_FOUND")
        await self.assert_not_found(
            "POST", f"{alice_path}/documents", BOB, "KNOWLEDGE_BASE_NOT_FOUND",
            files={"file": ("wrong-account.txt", BODY)},
        )
        for route in ("query", "query/stream"):
            await self.assert_not_found(
                "POST", f"{alice_path}/rag/{route}", BOB, "KNOWLEDGE_BASE_NOT_FOUND",
                json={"query": "What is Aurora?"},
            )
            await self.assert_not_found(
                "POST", f"{bob_path}/rag/{route}", BOB, "KNOWLEDGE_BASE_NOT_FOUND",
                json={"query": "What is Aurora?", "knowledge_base_ids": [bob_id, alice_id]},
            )
        self.account_rag.assert_not_awaited()
        self.assertEqual(len(list(self.uploads.iterdir())), 1)

    async def test_legacy_document_with_conflicting_owner_is_hidden_from_counts_and_retrieval(self):
        kb_id = await self.create_kb(BOB, "Bob notes")
        path = f"{BASES}/{kb_id}"
        file_path = await self.files.save("legacy.txt", BODY)
        doc = await self.documents.create(Document(
            None, kb_id, 1, "legacy.txt", file_path, len(BODY), "text/plain", stages=self.ingestion.new_stages(),
        ))
        await self.ingestion.process(doc.id)
        self.assertTrue(await self.chunks.list_by_document(doc.id))

        detail = await self.client.get(path, headers=BOB)
        self.assertEqual((detail.json()["doc_count"], detail.json()["chunk_count"]), (0, 0))
        docs = await self.client.get(f"{path}/documents", headers=BOB)
        self.assertEqual(docs.json()["documents"], [])
        for suffix in ("", "/chunks"):
            await self.assert_not_found("GET", f"{path}/documents/{doc.id}{suffix}", BOB, "DOCUMENT_NOT_FOUND")
        results = await self.client.post(f"{path}/retrieve", headers=BOB, json={"query": "Aurora"})
        self.assertEqual(results.status_code, 200, results.text)
        self.assertEqual(results.json()["results"], [])
        self.assertEqual((await self.client.delete(path, headers=BOB)).status_code, 204)
        self.assertTrue(Path(file_path).is_file())
        self.assertIsNotNone(await self.documents.get_by_id(doc.id))

    async def test_upload_waits_for_delete_and_never_saves_if_the_base_is_gone(self):
        kb_id = await self.create_kb(ALICE, "Alice notes")
        deleting = asyncio.Event()
        finish_delete = asyncio.Event()
        uploading = asyncio.Event()
        delete_record = self.kbs.delete

        async def pause_before_deleting_record(kb_id):
            deleting.set()
            await finish_delete.wait()
            return await delete_record(kb_id)

        async def start_upload():
            uploading.set()
            return await self.document_biz.upload(kb_id, 1, "aurora.txt", BODY)

        async with asyncio.timeout(10):
            with (
                patch.object(self.kbs, "delete", side_effect=pause_before_deleting_record),
                patch.object(self.files, "save", wraps=self.files.save) as save,
            ):
                async with asyncio.TaskGroup() as tasks:
                    tasks.create_task(self.kb_biz.delete_knowledge_base(kb_id, 1))
                    await deleting.wait()
                    upload = tasks.create_task(self.capture_upload_error(start_upload()))
                    await uploading.wait()
                    finish_delete.set()
                self.assertEqual(upload.result(), (ErrorCode.NOT_FOUND, "KNOWLEDGE_BASE_NOT_FOUND"))
                save.assert_not_awaited()
        self.assertEqual(list(self.uploads.iterdir()), [])
        self.assertEqual(await self.documents.list_all(), [])

    async def test_delete_after_registration_leaves_no_file_document_or_index(self):
        kb_id = await self.create_kb(ALICE, "Alice notes")
        path = f"{BASES}/{kb_id}"
        # Include an indexed document so the cascade must actually remove index entries.
        indexed = await self.document_biz.upload(kb_id, 1, "indexed.txt", BODY)
        self.assertTrue(await self.keywords.search("Aurora"))
        registered = asyncio.Event()
        start_parse = asyncio.Event()
        parse = self.document_biz.parse_document

        async def pause_before_parse(document_id, **kwargs):
            registered.set()
            await start_parse.wait()
            return await parse(document_id, **kwargs)

        async with asyncio.timeout(10):
            with patch.object(self.document_biz, "parse_document", side_effect=pause_before_parse):
                async with asyncio.TaskGroup() as tasks:
                    tasks.create_task(self.assert_not_found(
                        "POST", f"{path}/documents", ALICE, "DOCUMENT_NOT_FOUND",
                        files={"file": ("new.txt", BODY)},
                    ))
                    await registered.wait()
                    self.assertEqual(len(await self.documents.list_all()), 2)
                    response = await self.client.delete(path, headers=ALICE)
                    self.assertEqual(response.status_code, 204, response.text)
                    start_parse.set()

        self.assertIsNone(await self.kbs.get_by_id(kb_id))
        self.assertEqual(list(self.uploads.iterdir()), [])
        self.assertEqual(await self.documents.list_all(), [])
        self.assertEqual(await self.chunks.list_by_document(indexed.id), [])
        self.assertEqual(await self.keywords.search("Aurora"), [])
        self.assertEqual(await self.vectors.search([1.0] * 256), [])

    async def test_registration_failure_rolls_back_the_saved_file_and_document(self):
        kb_id = await self.create_kb(ALICE, "Alice notes")
        for method in ("commit", "refresh"):
            with self.subTest(failing_operation=method):
                async def fail_registration(*args):
                    self.assertEqual([path.read_bytes() for path in self.uploads.iterdir()], [BODY])
                    raise RuntimeError(f"{method} failed")

                with patch.object(AsyncSession, method, fail_registration):
                    with self.assertRaisesRegex(RuntimeError, f"{method} failed"):
                        await self.document_biz.upload(kb_id, 1, "aurora.txt", BODY)
                self.assertEqual(list(self.uploads.iterdir()), [])
                self.assertEqual(await self.documents.list_all(), [])

    async def test_parser_failure_preserves_the_registered_document_and_file(self):
        kb_id = await self.create_kb(ALICE, "Alice notes")
        with patch.object(TextParser, "parse", side_effect=RuntimeError("parse failed")):
            doc = await self.document_biz.upload(kb_id, 1, "aurora.txt", BODY)
        self.assertEqual(doc.stages["parse"]["status"], "failed")
        self.assertEqual(Path(doc.file_path).read_bytes(), BODY)
        self.assertIsNotNone(await self.documents.get_by_id(doc.id))

    @staticmethod
    async def capture_upload_error(upload):
        try:
            await upload
        except APIError as exc:
            return exc.code, exc.reason
        raise AssertionError("upload should have failed")
