using System;
using System.IO;
using UnityEngine;

namespace HoverSchool
{
    internal sealed class TrainingHud
    {
        [Serializable]
        private sealed class Progress
        {
            public int step, goal, updates, epoch, epochsPerUpdate;
            public bool optimizing;
            public string lesson;
            public int lessonIndex, lessonCount, skillEpisodes;
            public float skillPassRate;
            public bool curriculumStalled;
        }

        private sealed class History
        {
            private readonly float[] values;
            private int next;
            public int Count { get; private set; }
            public int Capacity => values.Length;
            public float this[int i] => values[(next - Count + i + Capacity) % Capacity];

            public History(int capacity) => values = new float[capacity];

            public void Add(float value)
            {
                values[next] = value;
                next = (next + 1) % Capacity;
                Count = Mathf.Min(Count + 1, Capacity);
            }
        }

        private static readonly Color Panel = new Color32(18, 27, 38, 246);
        private static readonly Color Plot = new Color32(31, 44, 58, 255);
        private static readonly Color Muted = new Color32(176, 195, 207, 255);
        private static readonly Color Mint = new Color32(105, 229, 188, 255);
        private static readonly Color Blue = new Color32(113, 197, 250, 255);
        private static readonly Color Amber = new Color32(255, 199, 127, 255);
        private readonly History speeds = new History(100);
        private readonly History returns = new History(40);
        private string snapshotPath;
        private Progress progress;
        private float nextPoll, sampleClock, episodeReturn, lastDelta;
        private int episode;
        private string lastFailure;
        private int lastFailureEpisode;
        private float lastPenalty;
        private bool expanded = true;
        private GUIStyle label;

        public void BeginEpisode()
        {
            if (episode > 0) returns.Add(episodeReturn);
            episode++;
            episodeReturn = 0f;
            lastDelta = 0f;
        }

        public void SampleSpeed(float speed)
        {
            sampleClock += Time.fixedDeltaTime;
            if (sampleClock < 0.1f) return;
            sampleClock -= 0.1f;
            speeds.Add(speed);
        }

        public void RecordReward(float delta, string failure = null)
        {
            episodeReturn += delta;
            lastDelta = delta;
            if (failure == null) return;
            lastFailure = failure;
            lastPenalty = delta;
            lastFailureEpisode = episode;
        }

        public void PollTrainer()
        {
            if (Time.unscaledTime < nextPoll) return;
            nextPoll = Time.unscaledTime + 0.2f;
            if (snapshotPath == null)
                snapshotPath = Application.isEditor
                    ? Path.GetFullPath(Path.Combine(Application.dataPath, "../../../artifacts/unity/editor-hud.json"))
                    : Environment.GetEnvironmentVariable("HOVER_TRAINING_STATUS") ?? "";
            if (snapshotPath.Length == 0) return;
            try
            {
                using var file = new FileStream(snapshotPath, FileMode.Open, FileAccess.Read,
                    FileShare.ReadWrite | FileShare.Delete);
                using var reader = new StreamReader(file);
                var latest = JsonUtility.FromJson<Progress>(reader.ReadToEnd());
                if (latest != null && latest.goal > 0) progress = latest;
            }
            catch (IOException) { } // First report may still be pending.
            catch (UnauthorizedAccessException) { }
        }

        public void Draw(bool connected, float height, float speed, float error)
        {
            if (!connected) progress = null;
            if (label == null) label = new GUIStyle(GUI.skin.label) { padding = new RectOffset() };
            const float width = 300f;
            bool course = progress != null && progress.lessonCount > 0;
            float panelHeight = course ? 487 : 407;
            float scale = Mathf.Min(1f, Screen.width / (width + 20f), Screen.height / (panelHeight + 20));
            Matrix4x4 original = GUI.matrix;
            GUI.matrix = Matrix4x4.Scale(new Vector3(scale, scale, 1));
            GUI.BeginGroup(new Rect(10, 10, width, expanded ? panelHeight : 38));
            Fill(new Rect(0, 0, width, expanded ? panelHeight : 38), Panel);
            Text(12, 8, "F450   /   Hover training", 16, Color.white, true);
            if (GUI.Button(new Rect(252, 7, 40, 23), expanded ? "Hide" : "Show")) expanded = !expanded;
            if (expanded)
            {
                Text(12, 38, !connected ? "Local simulation" : progress == null ? "Trainer connected" :
                    progress.optimizing ? "PPO optimizing" : "Collecting flight data", 12, Mint, true);
                Text(12, 57, progress == null ? "Trainer steps   —" :
                    $"Trainer steps   {progress.step:N0} / {progress.goal:N0}", 14, Color.white);
                Fill(new Rect(12, 82, 276, 4), Plot);
                if (progress != null)
                    Fill(new Rect(12, 82, 276 * Mathf.Clamp01((float)progress.step / progress.goal), 4), Mint);
                string epoch = progress == null || progress.epoch == 0 ? "—" :
                    $"{progress.epoch}/{progress.epochsPerUpdate}";
                Text(12, 93, progress == null ? "Session updates   —" : $"Session updates   {progress.updates:N0}", 13, Muted);
                Text(147, 93, (progress != null && progress.optimizing ? "Epoch   " : "Last epoch   ") + epoch, 13, Muted);
                Text(12, 121, $"Episode {episode:N0}", 15, Color.white, true);
                Text(147, 121, $"Return   {episodeReturn:F2}", 14, Mint);
                Text(12, 147, $"Height   {height:F2} m", 13, Muted);
                Text(147, 147, $"Target error   {error:F2} m", 13, Muted);
                Text(12, 168, $"Speed   {speed:F2} m/s", 13, Blue);
                Text(147, 168, $"Step reward   {lastDelta:+0.000;-0.000;0}", 13, Muted);
                Text(12, 194, lastFailure == null ? "Last penalty   —" :
                    $"Last penalty   {lastPenalty:F0}  ·  {lastFailure}  ·  Ep {lastFailureEpisode}", 13, Amber);
                Chart(226, "Speed (m/s)   ·   last 10 sim seconds", speeds, Blue);
                Chart(317, "Episode return   ·   last 40 episodes", returns, Mint);
                if (course)
                {
                    Text(12, 405, $"Lesson {progress.lessonIndex + 1}/{progress.lessonCount}: {progress.lesson}", 12, Mint, true);
                    Text(12, 429, $"Skill passes: {progress.skillPassRate:P0}  ({progress.skillEpisodes}/40 trials)", 12, Muted);
                    Text(12, 453, progress.curriculumStalled ? "STALLED: inspect stability before continuing" :
                        "Advance: at least 80% of 40 complete trials", 12, progress.curriculumStalled ? Amber : Muted);
                }
            }
            GUI.EndGroup();
            GUI.matrix = original;
        }

        private void Chart(float y, string title, History history, Color color)
        {
            Text(12, y, title, 13, Color.white, true);
            Rect area = new Rect(12, y + 22, 234, 48);
            Fill(area, Plot);
            if (history.Count == 0)
            {
                Text(18, y + 35, "Waiting for first sample", 12, Muted);
                return;
            }
            float low = 0f, high = 0f;
            for (int i = 0; i < history.Count; i++)
            {
                low = Mathf.Min(low, history[i]);
                high = Mathf.Max(high, history[i]);
            }
            if (high - low < 0.1f) high = low + 0.1f;
            Text(251, y + 19, high.ToString("0.#"), 11, Muted);
            Text(251, y + 52, low.ToString("0.#"), 11, Muted);
            float zero = area.yMax - 2 - (0f - low) / (high - low) * (area.height - 4);
            Fill(new Rect(area.x, zero, area.width, 1), Muted * 0.6f);
            Vector2 previous = default;
            for (int i = 0; i < history.Count; i++)
            {
                Vector2 point = new Vector2(area.x + 2 + i * (area.width - 4) / (history.Capacity - 1),
                    area.yMax - 2 - (history[i] - low) / (high - low) * (area.height - 4));
                if (i == 0) Fill(new Rect(point.x, point.y, 2, 2), color);
                else Line(previous, point, color);
                previous = point;
            }
        }

        private void Text(float x, float y, string value, int size, Color color, bool bold = false)
        {
            label.fontSize = size;
            label.fontStyle = bold ? FontStyle.Bold : FontStyle.Normal;
            label.normal.textColor = color;
            GUI.Label(new Rect(x, y, 300 - x, 24), value, label);
        }

        private static void Fill(Rect area, Color color)
        {
            Color old = GUI.color;
            GUI.color = color;
            GUI.DrawTexture(area, Texture2D.whiteTexture);
            GUI.color = old;
        }

        private static void Line(Vector2 from, Vector2 to, Color color)
        {
            var old = GUI.matrix;
            Vector2 delta = to - from;
            GUIUtility.RotateAroundPivot(Mathf.Atan2(delta.y, delta.x) * Mathf.Rad2Deg, from);
            Fill(new Rect(from.x, from.y, delta.magnitude, 1.8f), color);
            GUI.matrix = old;
        }
    }
}
