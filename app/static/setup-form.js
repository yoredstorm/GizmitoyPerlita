// Serialize the existing API contract, irrespective of where the controls are shown.
export function readEpisodeRequest(root=document){
  const $=id=>root.getElementById(id),v=id=>$(id).value,c=id=>$(id).checked,n=id=>Number(v(id));
  const source=v("source-mode"),execution=v("podcast-execution"),podcast=source==="podcast",free=podcast&&execution==="organic";
  const result={title:v("title"),guide:v("guide"),mode:v("mode"),turns_per_beat:n("turns-per-beat"),
    audio_enabled:c("audio-create"),genre:v("genre"),dynamic_enabled:c("dynamic-create"),source_mode:source,
    narrator:v("narrator"),source_kind:v("source-kind"),voice_direction:v("voice-direction"),podcast_rhythm:v("podcast-rhythm"),
    podcast_execution:execution,audience_intelligence:c("audience-intelligence"),automatic_moderation:c("automatic-moderation"),continuous_show:c("continuous-show"),audience_break_seconds:Number(v("audience-break-seconds")??15),autonomous_studio:free&&c("autonomous-studio"),
    conversational_audio:free&&c("conversational-audio"),natural_turntaking:free&&c("natural-turntaking"),
    fluid_dialogue:c("fluid-create"),sound_enabled:c("sound-create"),sound_level:n("sound-level")/100,
    audience_mode:v("audience-mode"),cross_episode_memory:c("memory-create"),track_playback:true};
  if(podcast){
    result.target_minutes=v("target-minutes")?n("target-minutes"):null;
    result.extra_exchanges=free?n("extra-exchanges"):0;
    result.promotions=[...$("promotion-fields").children].map(row=>Object.fromEntries([...row.querySelectorAll("[data-field]")].map(f=>[f.dataset.field,f.value])));
  }
  return result;
}
