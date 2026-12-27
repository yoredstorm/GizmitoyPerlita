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
from .profiles import default_profile, LEGACY_VOICE_IDS, VOICE_IDS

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
                if settings.get("voice_id")==LEGACY_VOICE_IDS[character]:
                    settings["voice_id"]=VOICE_IDS[character]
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
            (episode.id, episode.request.title, episode.request.mode,
             "finished" if episode.complete else "ready", now(), dumps(checkpoint)))

    def save_episode(self, episode, turn=None, comment=None, prepared=None, buffered_slot=None):
        # Checkpoint and accepted memory are committed in one transaction.
        with self.connect() as conn:
            self._save_episode(conn, episode)
            if turn and comment and turn.action in {"answer_comment", "comment_followup"} and (not episode.request.track_playback or not episode.request.audio_enabled or turn.airing_completed_at):
                conn.execute("""INSERT OR IGNORE INTO audience_replies VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                    (episode.id,turn.index,episode.request.mode,viewer_key(comment.name,comment.platform,comment.viewer_id),comment.name,
                     comment.id,comment.text,turn.speaker,turn.dialogue.text,episode.request.title,turn.created_at))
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
            conn.execute("DELETE FROM audio_assets WHERE episode_id=?", (episode_id,))
            conn.execute("DELETE FROM reaction_audio_assets WHERE episode_id=?", (episode_id,))
            conn.execute("DELETE FROM prepared_turns WHERE episode_id=?", (episode_id,))
            conn.execute("DELETE FROM buffered_turns WHERE episode_id=?", (episode_id,))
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
