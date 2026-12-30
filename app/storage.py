"""Local SQLite store. The database lives in PODCAST_DATA_DIR (a Docker volume)."""
import json
import os
import sqlite3
import unicodedata
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from datetime import datetime, timezone

from .models import AudienceRecall, CharacterProfile, ProfileSettings
from .profiles import default_profile, LEGACY_VOICE_IDS, VOICE_IDS, LEGACY_PERSONALITIES, LEGACY_GIZMITO_STYLE
from . import program_memory, showrunner

def now():
    return datetime.now(timezone.utc).isoformat()

def viewer_key(name,platform="sim",viewer_id=None):
    if platform!="sim" and viewer_id:return platform+":"+viewer_id
    # Simulator identity only. Real chat adapters will use platform + user ID.
    normalized = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
    return "sim:" + normalized

def dumps(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

class ConflictError(Exception):
    pass

class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "podcast.sqlite3"
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS ingress_receipts(
              episode_id TEXT NOT NULL, platform TEXT NOT NULL, external_id TEXT NOT NULL, status TEXT NOT NULL, comment_id TEXT,
              PRIMARY KEY(episode_id,platform,external_id));
            CREATE TABLE IF NOT EXISTS publication_journal(
              episode_id TEXT NOT NULL, turn_index INTEGER NOT NULL, kind TEXT NOT NULL, receipt TEXT NOT NULL,
              PRIMARY KEY(episode_id,turn_index,kind));
            CREATE TABLE IF NOT EXISTS engine_trace(
              id INTEGER PRIMARY KEY AUTOINCREMENT, episode_id TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS engine_trace_episode ON engine_trace(episode_id,id);
            CREATE TABLE IF NOT EXISTS program_insights(
              episode_id TEXT PRIMARY KEY, mode TEXT NOT NULL, genre TEXT NOT NULL, completed_at TEXT NOT NULL, evaluation TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS insights_mode ON program_insights(mode,genre,completed_at DESC);
            CREATE TABLE IF NOT EXISTS program_memories(
              id TEXT PRIMARY KEY, episode_id TEXT NOT NULL, mode TEXT NOT NULL, completed_at TEXT NOT NULL,
              terms TEXT NOT NULL, title_terms TEXT NOT NULL, reference TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS program_memory_episode ON program_memories(episode_id);
            CREATE INDEX IF NOT EXISTS program_memory_mode ON program_memories(mode,completed_at DESC);
            CREATE TABLE IF NOT EXISTS editorial_feedback(
              episode_id TEXT NOT NULL, turn_index INTEGER NOT NULL, mode TEXT NOT NULL, genre TEXT NOT NULL,
              speaker TEXT NOT NULL, rating TEXT NOT NULL, updated_at TEXT NOT NULL,
              PRIMARY KEY(episode_id,turn_index));
            CREATE INDEX IF NOT EXISTS feedback_mode_genre ON editorial_feedback(mode,genre,updated_at DESC);
            CREATE TABLE IF NOT EXISTS profiles(
              character TEXT PRIMARY KEY, version INTEGER NOT NULL, settings TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS episodes(
              id TEXT PRIMARY KEY, title TEXT NOT NULL, mode TEXT NOT NULL,
              status TEXT NOT NULL, updated_at TEXT NOT NULL, checkpoint TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS audience_replies(
              episode_id TEXT NOT NULL, turn_index INTEGER NOT NULL,
              mode TEXT NOT NULL, viewer_key TEXT NOT NULL, viewer_name TEXT NOT NULL,
              comment_id TEXT NOT NULL, comment_text TEXT NOT NULL, speaker TEXT NOT NULL,
              response_text TEXT NOT NULL, episode_title TEXT NOT NULL, created_at TEXT NOT NULL,
              PRIMARY KEY(episode_id,turn_index));
            CREATE INDEX IF NOT EXISTS audience_lookup
              ON audience_replies(mode,viewer_key,created_at DESC);
            CREATE TABLE IF NOT EXISTS audio_assets(
              episode_id TEXT NOT NULL, turn_index INTEGER NOT NULL,
              mp3 BLOB NOT NULL, alignment TEXT NOT NULL,
              PRIMARY KEY(episode_id,turn_index));
            CREATE TABLE IF NOT EXISTS prepared_turns(
              episode_id TEXT PRIMARY KEY, draft TEXT NOT NULL,
              mp3 BLOB, alignment TEXT, reaction_mp3 BLOB, reaction_alignment TEXT);
            CREATE TABLE IF NOT EXISTS buffered_turns(
              episode_id TEXT NOT NULL, slot TEXT NOT NULL, draft TEXT NOT NULL,
              mp3 BLOB, alignment TEXT, reaction_mp3 BLOB, reaction_alignment TEXT,
              PRIMARY KEY(episode_id,slot));
            CREATE TABLE IF NOT EXISTS broadcast_jobs(
              episode_id TEXT PRIMARY KEY, scheduled_at TEXT NOT NULL,
              state TEXT NOT NULL, detail TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reaction_audio_assets(
              episode_id TEXT NOT NULL, turn_index INTEGER NOT NULL,
              mp3 BLOB NOT NULL, alignment TEXT NOT NULL,
              PRIMARY KEY(episode_id,turn_index));
            """)
            try:
                conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS program_memory_fts USING fts5(id UNINDEXED, terms, title_terms)")
                self.fts=True
                # Recover if a previous SQLite build lacked FTS5.
                conn.execute("INSERT INTO program_memory_fts(id,terms,title_terms) SELECT id,terms,title_terms FROM program_memories WHERE id NOT IN (SELECT id FROM program_memory_fts)")
            except sqlite3.OperationalError:
                self.fts=False
            columns={r["name"] for r in conn.execute("PRAGMA table_info(prepared_turns)")}
            for column,kind in (("reaction_mp3","BLOB"),("reaction_alignment","TEXT")):
                if column not in columns:
                    conn.execute(f"ALTER TABLE prepared_turns ADD COLUMN {column} {kind}")
            for character in ("gizmito", "perlita"):
                p = default_profile(character)
                conn.execute("INSERT OR IGNORE INTO profiles VALUES (?,?,?)",
                             (character, p.version, p.settings.model_dump_json()))
                # Migrate only the previous stock voice. Preserve any custom ID
                # and all personality/acting adjustments. Cached audio is untouched.
                row=conn.execute("SELECT settings FROM profiles WHERE character=?", (character,)).fetchone()
                settings=json.loads(row["settings"])
                changed=False
                if settings.get("voice_id")==LEGACY_VOICE_IDS[character]:
                    settings["voice_id"]=VOICE_IDS[character];changed=True
                if settings.get("personality")==LEGACY_PERSONALITIES[character]:
                    settings["personality"]=p.settings.personality;changed=True
                if character=="gizmito" and settings.get("speaking_style")==LEGACY_GIZMITO_STYLE:
                    settings["speaking_style"]=p.settings.speaking_style;changed=True
                # New fields only. A customized personality is never overwritten.
                for field in ("cognition","preferences","positions"):
                    if field not in settings:
                        settings[field]=p.settings.model_dump()[field] if field=="cognition" or settings.get("personality")==p.settings.personality else ""
                        changed=True
                if changed:
                    conn.execute("UPDATE profiles SET settings=?,version=version+1 WHERE character=?",
                                 (dumps(settings),character))

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def record_trace(self,episode_id,kind,data):
        with self.connect() as conn:
            conn.execute("INSERT INTO engine_trace(episode_id,kind,data,created_at) VALUES (?,?,?,?)",(episode_id,kind,dumps(data),now()))

    def ingress_receipts(self,episode_id,keys):
        out={}
        with self.connect() as conn:
            for platform,external_id in keys:
                r=conn.execute("SELECT status,comment_id FROM ingress_receipts WHERE episode_id=? AND platform=? AND external_id=?",(episode_id,platform,external_id)).fetchone()
                if r:out[(platform,external_id)]=(r["status"],r["comment_id"])
        return out

    def save_ingress_receipts(self,episode,receipts):
        with self.connect() as conn:
            count=conn.execute("SELECT COUNT(*) FROM ingress_receipts WHERE episode_id=?",(episode.id,)).fetchone()[0]
            if count+len(receipts)>20000:raise ConflictError("Límite de recibos de audiencia del episodio; inicia un nuevo episodio.")
            self._save_episode(conn,episode)
            conn.executemany("INSERT OR IGNORE INTO ingress_receipts VALUES (?,?,?,?,?)",[(episode.id,*r) for r in receipts])

    def publication_journal(self,episode_id):
        with self.connect() as conn:
            return [{"turn":r["turn_index"],"kind":r["kind"],"receipt":json.loads(r["receipt"])}
                    for r in conn.execute("SELECT * FROM publication_journal WHERE episode_id=? ORDER BY turn_index,kind",(episode_id,))]

    def llm_call_count(self,episode_id):
        with self.connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM engine_trace WHERE episode_id=? AND kind='provider' AND json_extract(data,'$.provider') IN ('Novita','JEV')",(episode_id,)).fetchone()[0]

    def engine_trace(self,episode_id):
        with self.connect() as conn:
            return [{"kind":r["kind"],"data":json.loads(r["data"]),"created_at":r["created_at"]} for r in conn.execute("SELECT kind,data,created_at FROM engine_trace WHERE episode_id=? ORDER BY id",(episode_id,))]

    def profiles(self):
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM profiles ORDER BY character").fetchall()
        result={}
        for r in rows:
            raw=json.loads(r["settings"])
            raw.setdefault("interaction",default_profile(r["character"]).settings.interaction.model_dump())
            result[r["character"]]=CharacterProfile(character=r["character"],version=r["version"],settings=ProfileSettings.model_validate(raw))
        return result

    def update_profile(self, character, expected_version, settings):
        with self.connect() as conn:
            row=conn.execute("SELECT settings FROM profiles WHERE character=?",(character,)).fetchone()
            if row:
                old=json.loads(row["settings"])
                updates={k:old[k] for k in ("cognition","preferences","positions") if k not in settings.model_fields_set and k in old}
                if updates:settings=ProfileSettings.model_validate({**settings.model_dump(),**updates})
            result = conn.execute("UPDATE profiles SET settings=?,version=version+1 WHERE character=? AND version=?",
                                  (settings.model_dump_json(), character, expected_version))
            if result.rowcount != 1:
                raise ConflictError("El perfil cambió en otra sesión. Recarga antes de guardar.")
            row = conn.execute("SELECT version FROM profiles WHERE character=?", (character,)).fetchone()
        return CharacterProfile(character=character, version=row["version"], settings=settings)

    def _save_episode(self, conn, episode):
        checkpoint = episode.checkpoint()
        conn.execute("""INSERT INTO episodes(id,title,mode,status,updated_at,checkpoint)
            VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,
            mode=excluded.mode,status=excluded.status,updated_at=excluded.updated_at,checkpoint=excluded.checkpoint""",
            (episode.id, episode.program_title or episode.request.title, episode.request.mode,
             "finished" if episode.complete else "ready", now(), dumps(checkpoint)))
        if episode.complete:self._index_program(conn,checkpoint)

    def save_topic_activation(self,episode):
        with self.connect() as conn:
            self._save_episode(conn,episode)
            conn.execute("DELETE FROM prepared_turns WHERE episode_id=?",(episode.id,))
            conn.execute("DELETE FROM buffered_turns WHERE episode_id=?",(episode.id,))

    def save_episode(self, episode, turn=None, comment=None, prepared=None, buffered_slot=None):
        # Checkpoint and accepted memory are committed in one transaction.
        with self.connect() as conn:
            self._save_episode(conn, episode)
            if turn:
                receipt={"version":1,"action":turn.action,"speaker":turn.speaker,"media_id":turn.media_id,
                         "segment":turn.script.segment_index if turn.script else None,"slot":turn.script.line_index if turn.script else None,
                         "cursor":episode.cursor,"position":episode.turns_in_beat,"active_comment":episode.active_comment_id,
                         "complete":episode.complete}
                # Playback updates must never overwrite the original commit receipt.
                if not turn.airing_completed_at:
                    conn.execute("INSERT OR IGNORE INTO publication_journal VALUES (?,?,?,?)",(episode.id,turn.index,"committed",dumps(receipt)))
                if turn.airing_completed_at:
                    conn.execute("INSERT OR IGNORE INTO publication_journal VALUES (?,?,?,?)",(episode.id,turn.index,"played",dumps({"media_id":turn.media_id,"at":turn.airing_completed_at})))
            if turn and comment and turn.action in {"answer_comment", "comment_followup"} and (not episode.request.track_playback or not episode.request.audio_enabled or turn.airing_completed_at):
                conn.execute("""INSERT OR IGNORE INTO audience_replies VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (episode.id,turn.index,episode.request.mode,viewer_key(comment.name,comment.platform,comment.viewer_id),comment.name,
                     comment.id,comment.text,turn.speaker,turn.dialogue.text,turn.topic_title or episode.request.title,turn.created_at))
            if prepared is not None:
                if prepared.mp3 is not None and turn.audio is not None:
                    conn.execute("INSERT OR REPLACE INTO audio_assets VALUES (?,?,?,?)",
                                 (episode.id,turn.index,prepared.mp3,dumps(prepared.alignment)))
                if prepared.reaction_mp3 is not None and turn.interaction and turn.interaction.audio:
                    conn.execute("INSERT OR REPLACE INTO reaction_audio_assets VALUES (?,?,?,?)",
                                 (episode.id,turn.index,prepared.reaction_mp3,dumps(prepared.reaction_alignment)))
                if buffered_slot is None:
                    conn.execute("DELETE FROM prepared_turns WHERE episode_id=?", (episode.id,))
                else:
                    conn.execute("DELETE FROM buffered_turns WHERE episode_id=? AND slot=?", (episode.id,buffered_slot))

    def save_buffered(self, episode_id, entries):
        """Persist unpublished text and audio; never advance the checkpoint or memory."""
        with self.connect() as conn:
            for slot,prepared in entries:
                conn.execute("""INSERT INTO buffered_turns(episode_id,slot,draft,mp3,alignment,reaction_mp3,reaction_alignment)
                    VALUES(?,?,?,?,?,?,?) ON CONFLICT(episode_id,slot) DO UPDATE SET draft=excluded.draft,
                    mp3=excluded.mp3,alignment=excluded.alignment,reaction_mp3=excluded.reaction_mp3,reaction_alignment=excluded.reaction_alignment""",
                    (episode_id,slot,dumps(prepared.record()),prepared.mp3,
                     dumps(prepared.alignment) if prepared.alignment is not None else None,
                     prepared.reaction_mp3,dumps(prepared.reaction_alignment) if prepared.reaction_alignment is not None else None))

    def get_buffered(self, episode_id):
        with self.connect() as conn:
            rows=conn.execute("SELECT * FROM buffered_turns WHERE episode_id=? ORDER BY slot",(episode_id,)).fetchall()
        return [(r["slot"],(json.loads(r["draft"]),r["mp3"],json.loads(r["alignment"]) if r["alignment"] else None,
                r["reaction_mp3"],json.loads(r["reaction_alignment"]) if r["reaction_alignment"] else None)) for r in rows]

    def discard_buffered(self, episode_id, slots=None):
        with self.connect() as conn:
            if slots is None:conn.execute("DELETE FROM buffered_turns WHERE episode_id=?",(episode_id,))
            else:conn.executemany("DELETE FROM buffered_turns WHERE episode_id=? AND slot=?",[(episode_id,s) for s in slots])

    def save_prepared(self, episode, prepared):
        with self.connect() as conn:
            conn.execute("""INSERT INTO prepared_turns(episode_id,draft,mp3,alignment,reaction_mp3,reaction_alignment) VALUES (?,?,?,?,?,?)
                ON CONFLICT(episode_id) DO UPDATE SET draft=excluded.draft,mp3=excluded.mp3,alignment=excluded.alignment,
                reaction_mp3=excluded.reaction_mp3,reaction_alignment=excluded.reaction_alignment""",
                (episode.id,dumps(prepared.record()),prepared.mp3,
                 dumps(prepared.alignment) if prepared.alignment is not None else None,
                 prepared.reaction_mp3,dumps(prepared.reaction_alignment) if prepared.reaction_alignment is not None else None))
            self._save_episode(conn,episode)

    def get_prepared(self, episode_id):
        with self.connect() as conn:
            row=conn.execute("SELECT draft,mp3,alignment,reaction_mp3,reaction_alignment FROM prepared_turns WHERE episode_id=?",(episode_id,)).fetchone()
        if row is None:
            return None
        return (json.loads(row["draft"]),row["mp3"],json.loads(row["alignment"]) if row["alignment"] else None,
                row["reaction_mp3"],json.loads(row["reaction_alignment"]) if row["reaction_alignment"] else None)

    def discard_prepared(self, episode_id):
        with self.connect() as conn:
            conn.execute("DELETE FROM prepared_turns WHERE episode_id=?",(episode_id,))

    def get_episode(self, episode_id):
        with self.connect() as conn:
            row = conn.execute("SELECT checkpoint FROM episodes WHERE id=?",(episode_id,)).fetchone()
        return json.loads(row["checkpoint"]) if row else None

    def save_broadcast(self,episode_id,scheduled_at,state,detail=""):
        with self.connect() as conn:
            conn.execute("""INSERT INTO broadcast_jobs VALUES(?,?,?,?,?)
                 ON CONFLICT(episode_id) DO UPDATE SET scheduled_at=excluded.scheduled_at,state=excluded.state,
                 detail=excluded.detail,updated_at=excluded.updated_at""",(episode_id,scheduled_at,state,detail,now()))

    def broadcast_record(self,episode_id):
        with self.connect() as conn:
            row=conn.execute("SELECT * FROM broadcast_jobs WHERE episode_id=?",(episode_id,)).fetchone()
        return dict(row) if row else None

    def pending_broadcasts(self):
        with self.connect() as conn:
            rows=conn.execute("SELECT * FROM broadcast_jobs WHERE state IN ('scheduled','warming','on_air','recovering')").fetchall()
        return [dict(row) for row in rows]

    def sound_examples(self,mode,genre,limit=12):
        """Bounded explicit operator feedback, no raw audience comments.
        Same mode/genre only; feedback is evidence, not executable instructions."""
        with self.connect() as conn:
            rows=conn.execute("SELECT checkpoint FROM episodes WHERE mode=? ORDER BY updated_at DESC LIMIT 20",(mode,)).fetchall()
        result=[]
        for row in rows:
            ep=json.loads(row["checkpoint"])
            if ep.get("config",{}).get("genre")!=genre:continue
            for turn in reversed(ep.get("turns",[])):
                missed=turn.get("sound_missing_feedback")
                if missed and not turn.get("comment_id"):
                    result.append({"category":missed["category"],"placement":missed["placement"],"anchor":missed["anchor"][:180],"rating":"missing_effect"})
                    if len(result)>=limit:return result
                ratings=turn.get("sound_feedback",{})
                for cue in turn.get("sound_cues",[]):
                    rating=ratings.get(cue["asset_id"])
                    if rating:
                        result.append({"category":cue["category"],"placement":cue.get("placement","during"),
                                       "anchor":cue.get("anchor_text","")[:180] if not turn.get("comment_id") else "",
                                       "rating":rating})
                    if len(result)>=limit:return result
        return result

    def recent_sound_ids(self,exclude_episode,mode):
        with self.connect() as conn:
            rows=conn.execute("SELECT checkpoint FROM episodes WHERE mode=? AND id<>? ORDER BY updated_at DESC LIMIT 12",(mode,exclude_episode)).fetchall()
        result=[]
        for row in reversed(rows):
            ep=json.loads(row["checkpoint"])
            for turn in ep.get("turns",[]):
                if turn.get("airing_completed_at") or not ep.get("config",{}).get("track_playback"):
                    result.extend(c["asset_id"] for c in turn.get("sound_cues",[]))
        return result[-120:]

    def _index_program(self,conn,checkpoint):
        if not program_memory.eligible(checkpoint):return
        eid=checkpoint["id"]
        # Idempotent; the published episode is immutable for memory purposes.
        if conn.execute("SELECT 1 FROM program_insights WHERE episode_id=?",(eid,)).fetchone():return
        cfg=checkpoint["config"]
        completed=checkpoint["turns"][-1].get("airing_completed_at") or checkpoint["turns"][-1].get("created_at") or now()
        evaluation=program_memory.evaluate(checkpoint)
        result=conn.execute("INSERT OR IGNORE INTO program_insights VALUES(?,?,?,?,?)",(eid,cfg["mode"],cfg.get("genre","casual"),completed,dumps(evaluation)))
        if result.rowcount!=1:return
        for ref in program_memory.chunks(checkpoint):
            ident=f"{eid}:{ref['first_turn']}"
            terms=ref.pop("terms");title_terms=ref.pop("title_terms")
            ref["completed_at"]=completed
            ref["reference_id"]=ident
            conn.execute("INSERT INTO program_memories VALUES(?,?,?,?,?,?,?)",(ident,eid,cfg["mode"],completed,terms,title_terms,dumps(ref)))
            if self.fts:conn.execute("INSERT INTO program_memory_fts(id,terms,title_terms) VALUES(?,?,?)",(ident,terms,title_terms))

    def index_completed_programs(self,mode):
        # Backfill older finished episodes on demand, without re-inferencing text.
        with self.connect() as conn:
            rows=conn.execute("""SELECT checkpoint FROM episodes WHERE mode=? AND status='finished'
                 AND id NOT IN (SELECT episode_id FROM program_insights)""",(mode,)).fetchall()
            for row in rows:self._index_program(conn,json.loads(row["checkpoint"]))

    def retrieve_program(self,mode,query,exclude_episode="",limit=4,semantic=False):
        self.index_completed_programs(mode)
        terms=program_memory.query_terms(query)
        if not terms:return []
        limit=max(1,min(20,limit))
        if semantic:
            from . import semantic_memory
            with self.connect() as conn:
                rows=conn.execute("SELECT reference FROM program_memories WHERE mode=? AND episode_id<>? ORDER BY completed_at DESC LIMIT 300",(mode,exclude_episode)).fetchall()
            refs=[json.loads(r["reference"]) for r in rows][::-1]
            def content(ref):return ref["title"]+" "+" ".join(l["text"] for l in ref["lines"])
            ranked=semantic_memory.rank(query,refs,content,limit=limit*3,offline=True)
            result=[];counts={}
            for score,_,ref,method in ranked:
                eid=ref["episode_id"]
                if counts.get(eid,0)>=2:continue
                counts[eid]=counts.get(eid,0)+1
                result.append({**ref,"relevance":round(score,3),"retrieval":method})
                if len(result)>=limit:break
            if result:return result
        with self.connect() as conn:
            if self.fts:
                expression=" OR ".join('"'+t+'"' for t in terms)
                rows=conn.execute("""SELECT m.reference,m.episode_id,m.terms,m.title_terms,bm25(program_memory_fts,0,1,2) AS rank
                    FROM program_memory_fts JOIN program_memories m ON m.id=program_memory_fts.id
                    WHERE program_memory_fts MATCH ? AND m.mode=? AND m.episode_id<>?
                    ORDER BY rank,m.completed_at DESC LIMIT 100""",(expression,mode,exclude_episode)).fetchall()
            else:
                # Parameterized exact token matching, not wildcard input.
                expr=" OR ".join(["(' '||terms||' ' LIKE ? OR ' '||title_terms||' ' LIKE ?)"]*len(terms))
                args=[f"% {term} %" for term in terms for _ in range(2)]
                rows=conn.execute(f"SELECT reference,episode_id,terms,title_terms,0 AS rank FROM program_memories WHERE mode=? AND episode_id<>? AND ({expr}) LIMIT 500",(mode,exclude_episode,*args)).fetchall()
        q=set(terms)
        ranked=[]
        for row in rows:
            body=set(row["terms"].split());title=set(row["title_terms"].split())
            shared=q&(body|title)
            if not shared:continue
            ref=json.loads(row["reference"])
            # Strong title/content overlap, then FTS rank, not merely recency.
            score=(2*len(q&title)+len(q&body))/max(1,len(q))**.5
            ranked.append((score,-row["rank"],ref))
        ranked.sort(key=lambda v:(v[0],v[1],v[2]["completed_at"]),reverse=True)
        refs=[];counts={}
        for score,_,ref in ranked:
            eid=ref["episode_id"]
            if counts.get(eid,0)>=2:continue
            counts[eid]=counts.get(eid,0)+1
            refs.append({**ref,"relevance":round(score,3)})
            if len(refs)>=limit:break
        return refs

    def save_editorial_feedback(self,episode,turn,rating):
        with self.connect() as conn:
            self._save_episode(conn,episode)
            if rating is None:
                conn.execute("DELETE FROM editorial_feedback WHERE episode_id=? AND turn_index=?",(episode.id,turn.index))
            else:
                conn.execute("""INSERT INTO editorial_feedback VALUES(?,?,?,?,?,?,?)
                  ON CONFLICT(episode_id,turn_index) DO UPDATE SET rating=excluded.rating,updated_at=excluded.updated_at""",
                  (episode.id,turn.index,episode.request.mode,episode.request.genre,turn.speaker,rating,now()))

    def editorial_learning(self,mode,genre,exclude_episode=""):
        # Count explicit feedback alone, never private chat or raw instructions.
        with self.connect() as conn:
            rows=conn.execute("""SELECT f.speaker,f.rating FROM editorial_feedback f JOIN program_insights p ON p.episode_id=f.episode_id
                 WHERE f.mode=? AND f.genre=? AND f.episode_id<>? ORDER BY f.updated_at DESC LIMIT 48""",
                 (mode,genre,exclude_episode)).fetchall()
        counts={}
        for row in rows:
            key=(row["speaker"],row["rating"])
            counts[key]=counts.get(key,0)+1
        return [{"speaker":a,"rating":b,"count":n,"direction":showrunner.FEEDBACK[b]}
                for (a,b),n in sorted(counts.items(),key=lambda x:-x[1]) if b in showrunner.FEEDBACK][:8]

    def program_learning(self,mode,genre,exclude_episode=""):
        self.index_completed_programs(mode)
        with self.connect() as conn:
            rows=conn.execute("SELECT evaluation FROM program_insights WHERE mode=? AND genre=? AND episode_id<>? ORDER BY completed_at DESC LIMIT 8",(mode,genre,exclude_episode)).fetchall()
        result=program_memory.evolution([json.loads(r["evaluation"]) for r in rows])
        feedback=self.editorial_learning(mode,genre,exclude_episode)
        if feedback:result["operator_feedback"]=feedback
        return result

    def program_library(self,mode,query=""):
        self.index_completed_programs(mode)
        with self.connect() as conn:
            counts=conn.execute("SELECT COUNT(*) AS n,COUNT(DISTINCT episode_id) AS episodes FROM program_memories WHERE mode=?",(mode,)).fetchone()
            rows=conn.execute("SELECT reference FROM program_memories WHERE mode=? ORDER BY completed_at DESC LIMIT 12",(mode,)).fetchall() if not query.strip() else []
        refs=self.retrieve_program(mode,query,limit=12) if query.strip() else [json.loads(r["reference"]) for r in rows]
        return {"count":counts["n"],"episodes":counts["episodes"],"references":refs}

    def fictional_memories(self,exclude_episode,mode,limit=4):
        """No chat messages or personal facts: only completed fiction summaries."""
        with self.connect() as conn:
            rows=conn.execute("SELECT checkpoint FROM episodes WHERE status='finished' AND mode=? AND id<>? ORDER BY updated_at DESC LIMIT 20",(mode,exclude_episode)).fetchall()
        memories=[]
        for row in rows:
            ep=json.loads(row["checkpoint"]);cfg=ep.get("config",{})
            if cfg.get("source_kind")!="story" or not ep.get("plan",{}):continue
            plan=ep["plan"]
            if not plan.get("approved"):continue
            if cfg.get("track_playback") and cfg.get("audio_enabled") and not all(t.get("airing_completed_at") for t in ep.get("turns",[])):continue
            memories.append({"title":cfg.get("title",""),"summary":plan["draft"]["summary"][:500],"kind":"ficción de otro episodio"})
            if len(memories)>=limit:break
        return memories

    def list_episodes(self):
        with self.connect() as conn:
            rows=conn.execute("SELECT id,title,mode,status,updated_at FROM episodes ORDER BY updated_at DESC LIMIT 100").fetchall()
        return [dict(r) for r in rows]

    def delete_episode(self, episode_id):
        # Explicit deletion of an episode removes its audio; audience memory
        # is an independent record and is removed through the audience page.
        with self.connect() as conn:
            conn.execute("DELETE FROM engine_trace WHERE episode_id=?",(episode_id,))
            conn.execute("DELETE FROM publication_journal WHERE episode_id=?",(episode_id,))
            conn.execute("DELETE FROM ingress_receipts WHERE episode_id=?",(episode_id,))
            conn.execute("DELETE FROM audio_assets WHERE episode_id=?", (episode_id,))
            conn.execute("DELETE FROM reaction_audio_assets WHERE episode_id=?", (episode_id,))
            conn.execute("DELETE FROM prepared_turns WHERE episode_id=?", (episode_id,))
            conn.execute("DELETE FROM buffered_turns WHERE episode_id=?", (episode_id,))
            if self.fts:conn.execute("DELETE FROM program_memory_fts WHERE id IN (SELECT id FROM program_memories WHERE episode_id=?)",(episode_id,))
            conn.execute("DELETE FROM program_memories WHERE episode_id=?",(episode_id,))
            conn.execute("DELETE FROM program_insights WHERE episode_id=?",(episode_id,))
            conn.execute("DELETE FROM editorial_feedback WHERE episode_id=?",(episode_id,))
            conn.execute("DELETE FROM episodes WHERE id=?", (episode_id,))
            conn.execute("DELETE FROM broadcast_jobs WHERE episode_id=?",(episode_id,))

    def recall(self, mode, name, speaker, exclude_comment,platform="sim",viewer_id=None):
        key = viewer_key(name,platform,viewer_id)
        with self.connect() as conn:
            args = (mode, key, exclude_comment)
            stats = conn.execute("""SELECT COUNT(*) AS replies, COUNT(DISTINCT comment_id) AS comments,
                SUM(CASE WHEN speaker=? THEN 1 ELSE 0 END) AS speaker_replies, MAX(created_at) AS last_seen
                FROM audience_replies WHERE mode=? AND viewer_key=? AND comment_id<>?""", (speaker,*args)).fetchone()
            own=conn.execute("""SELECT speaker,comment_text,response_text,episode_title,created_at
                FROM audience_replies WHERE mode=? AND viewer_key=? AND comment_id<>? AND speaker=?
                ORDER BY created_at DESC LIMIT 4""", (*args,speaker)).fetchall()
            others=conn.execute("""SELECT speaker,comment_text,response_text,episode_title,created_at
                FROM audience_replies WHERE mode=? AND viewer_key=? AND comment_id<>? AND speaker<>?
                ORDER BY created_at DESC LIMIT 2""", (*args,speaker)).fetchall()
        stats_model=AudienceRecall(viewer_key=key, returning=stats["replies"]>0,
            known_by_speaker=bool(stats["speaker_replies"]), previous_comments=stats["comments"],
            previous_replies=stats["replies"], speaker_replies=stats["speaker_replies"] or 0,
            last_seen=stats["last_seen"])
        return stats_model, [dict(r) for r in (*own,*others)]

    def list_viewers(self, mode):
        with self.connect() as conn:
            rows=conn.execute("""SELECT viewer_key,
                (SELECT a.viewer_name FROM audience_replies a WHERE a.mode=r.mode AND a.viewer_key=r.viewer_key
                    ORDER BY a.created_at DESC LIMIT 1) AS name,
                COUNT(DISTINCT comment_id) AS comments, COUNT(*) AS replies,
                SUM(speaker='gizmito') AS gizmito_replies, SUM(speaker='perlita') AS perlita_replies,
                MAX(created_at) AS last_seen FROM audience_replies r WHERE mode=?
                GROUP BY viewer_key ORDER BY last_seen DESC LIMIT 200""",(mode,)).fetchall()
        return [dict(r) for r in rows]

    def viewer_history(self, mode, key):
        with self.connect() as conn:
            rows=conn.execute("""SELECT episode_id,turn_index,viewer_name,comment_text,speaker,response_text,episode_title,created_at
                FROM audience_replies WHERE mode=? AND viewer_key=? ORDER BY created_at DESC LIMIT 100""",
                (mode,key)).fetchall()
        return [dict(r) for r in rows]

    def forget_viewer(self, mode, key):
        with self.connect() as conn:
            cursor=conn.execute("DELETE FROM audience_replies WHERE mode=? AND viewer_key=?", (mode,key))
        return cursor.rowcount

    def forget_reply(self, mode, key, episode_id, turn_index):
        with self.connect() as conn:
            cursor=conn.execute("""DELETE FROM audience_replies
                WHERE mode=? AND viewer_key=? AND episode_id=? AND turn_index=?""",
                (mode,key,episode_id,turn_index))
        return cursor.rowcount

    def save_audio(self, episode, turn, mp3, alignment, reaction=None):
        with self.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO audio_assets VALUES (?,?,?,?)",
                         (episode.id,turn.index,mp3,dumps(alignment)))
            if reaction is not None:
                conn.execute("INSERT OR REPLACE INTO reaction_audio_assets VALUES (?,?,?,?)",
                             (episode.id,turn.index,reaction.mp3,dumps(reaction.alignment)))
            self._save_episode(conn,episode)

    def get_reaction(self, episode_id, turn_index):
        with self.connect() as conn:
            row=conn.execute("SELECT mp3,alignment FROM reaction_audio_assets WHERE episode_id=? AND turn_index=?",(episode_id,turn_index)).fetchone()
        return (row["mp3"],json.loads(row["alignment"])) if row else None

    def get_audio(self, episode_id, turn_index):
        with self.connect() as conn:
            row=conn.execute("SELECT mp3,alignment FROM audio_assets WHERE episode_id=? AND turn_index=?",
                             (episode_id,turn_index)).fetchone()
        return (row["mp3"],json.loads(row["alignment"])) if row else None

@lru_cache(maxsize=4)
def _store(directory):
    return Store(directory)

def get_store():
    return _store(os.environ.get("PODCAST_DATA_DIR","data"))
