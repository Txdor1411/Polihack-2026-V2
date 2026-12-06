using System.Collections.Generic;
using UnityEngine;

namespace HoverSchool
{
    [DefaultExecutionOrder(-200)]
    [RequireComponent(typeof(DroneAgent), typeof(F450Physics))]
    public sealed class DronePlaygroundUI : MonoBehaviour
    {
        public Camera labCamera;
        public string checkpointLabel, runLabel;
        [Range(1f, 10f)] public float pushForceNewtons = 1f;
        private DroneAgent agent;
        private F450Physics aircraft;
        private Vector3 pushForce, forward, right;
        private float pushRemaining, pushStarted, peakError, settledFor, started, previousTimeScale;
        private int episode;
        private bool paused, measuringRecovery;
        private string recovery = "Try a gentle 1 N push.";
        private Transform marker;
        private Material markerMaterial;
        private Texture2D panelTexture;
        private GUIStyle panelStyle, titleStyle, textStyle, valueStyle, buttonStyle, smallStyle;
        private readonly Color accent = new Color(0.42f, 0.9f, 0.73f);
        private readonly HashSet<KeyCode> heldKeys = new HashSet<KeyCode>();

        public bool IsPushing => pushRemaining > 0f;
        public float PositionError => Vector3.Distance(aircraft.Body.position, agent.TargetPosition);
        public float Speed => aircraft.Body.linearVelocity.magnitude;
        private bool Settled => PositionError <= .15f && Speed <= .1f &&
            (!agent.recoveryPolicy || (Mathf.Abs(agent.HeadingErrorDegrees) <= 5f && agent.AngularSpeed <= .1f
                && Vector3.Dot(aircraft.Body.rotation * Vector3.up, Vector3.up) > .98f));

        private void Awake()
        {
            agent = GetComponent<DroneAgent>();
            aircraft = GetComponent<F450Physics>();
            agent.interactivePlay = true;
            foreach (var controller in GetComponents<HoverController>()) controller.enabled = false;
            foreach (var controller in GetComponents<PitchController>()) controller.enabled = false;
            forward = Quaternion.Euler(0, transform.eulerAngles.y, 0) * Vector3.forward;
            right = Quaternion.Euler(0, transform.eulerAngles.y, 0) * Vector3.right;
            previousTimeScale = Time.timeScale;
            Time.timeScale = 1f;
        }

        private void Start()
        {
            var target = new GameObject("Learned hover target");
            marker = target.transform;
            markerMaterial = new Material(Shader.Find("Sprites/Default")) { color = accent };
            var ring = target.AddComponent<LineRenderer>();
            ring.useWorldSpace = false;
            ring.loop = true;
            ring.widthMultiplier = .009f;
            ring.positionCount = 48;
            ring.sharedMaterial = markerMaterial;
            for (int i = 0; i < ring.positionCount; i++)
            {
                float angle = i * Mathf.PI * 2f / ring.positionCount;
                ring.SetPosition(i, new Vector3(Mathf.Cos(angle), 0, Mathf.Sin(angle)) * .15f);
            }
        }

        private void FixedUpdate()
        {
            if (episode != agent.EpisodeNumber)
            {
                episode = agent.EpisodeNumber;
                pushRemaining = 0;
                measuringRecovery = false;
                peakError = 0;
                started = Time.time;
                recovery = "Try a gentle 1 N push.";
            }
            if (agent.FlightStopped)
            {
                if (measuringRecovery) recovery = "Recovery failed — reset to try again.";
                pushRemaining = 0;
                measuringRecovery = false;
                return;
            }
            if (IsPushing)
            {
                float duration = Mathf.Min(Time.fixedDeltaTime, pushRemaining);
                aircraft.Body.AddForce(pushForce * (duration / Time.fixedDeltaTime), ForceMode.Force);
                pushRemaining = Mathf.Max(0, pushRemaining - duration);
            }
            if (!measuringRecovery) return;
            peakError = Mathf.Max(peakError, PositionError);
            settledFor = !IsPushing && Settled
                ? settledFor + Time.fixedDeltaTime : 0f;
            if (settledFor >= .5f)
            {
                recovery = $"Recovered in {Time.time - pushStarted:F2} s";
                measuringRecovery = false;
                Debug.Log($"HOVER_PLAY: {recovery}; peak error {peakError:F3} m.");
            }
        }

        public void Push(Vector3 direction)
        {
            if (paused || agent.FlightStopped || direction.sqrMagnitude < .0001f) return;
            pushForce = direction.normalized * Mathf.Clamp(pushForceNewtons, 1f, 10f);
            pushRemaining = .2f;
            pushStarted = Time.time;
            settledFor = 0;
            peakError = PositionError;
            measuringRecovery = true;
            recovery = "Measuring recovery...";
            aircraft.Body.WakeUp();
            Debug.Log($"HOVER_PLAY: Push {pushForce} N for 0.20 s.");
        }

        public void ResetFlight()
        {
            pushRemaining = 0;
            measuringRecovery = false;
            paused = false;
            Time.timeScale = 1f;
            agent.EndEpisode();
        }

        private void Pause()
        {
            paused = !paused;
            Time.timeScale = paused ? 0f : 1f;
        }

        private void LateUpdate()
        {
            if (marker != null) marker.position = agent.TargetPosition;
            if (labCamera == null || aircraft.Body == null) return;
            Vector3 centre = (aircraft.Body.position + agent.TargetPosition) * .5f;
            float separation = Vector3.Distance(aircraft.Body.position, agent.TargetPosition);
            Vector3 offset = new Vector3(1.9f, 1.3f, -2.3f) * (1f + separation * .5f);
            labCamera.transform.position = Vector3.Lerp(labCamera.transform.position, centre + offset,
                1f - Mathf.Exp(-4f * Time.unscaledDeltaTime));
            labCamera.transform.LookAt(centre);
        }

        private void OnGUI()
        {
            if (aircraft == null || aircraft.Body == null) return;
            var key = Event.current;
            if (key.type == EventType.KeyUp) heldKeys.Remove(key.keyCode);
            if (key.type == EventType.KeyDown)
            {
                if (!heldKeys.Add(key.keyCode)) { key.Use(); return; }
                switch (key.keyCode)
                {
                    case KeyCode.W: Push(forward); break;
                    case KeyCode.S: Push(-forward); break;
                    case KeyCode.A: Push(-right); break;
                    case KeyCode.D: Push(right); break;
                    case KeyCode.E: Push(Vector3.up); break;
                    case KeyCode.Q: Push(Vector3.down); break;
                    case KeyCode.R: ResetFlight(); break;
                    case KeyCode.T: RecoveryTrial(); break;
                    case KeyCode.Space: Pause(); break;
                    default: return;
                }
                key.Use();
            }
            EnsureStyles();
            Matrix4x4 original = GUI.matrix;
            Color background = GUI.backgroundColor;
            bool wasEnabled = GUI.enabled;
            float scale = Mathf.Min(Screen.width / 1100f, Screen.height / 860f);
            GUI.matrix = Matrix4x4.Scale(Vector3.one * scale);
            GUILayout.BeginArea(new Rect(20, 20, 325, 820), panelStyle);
            GUILayout.Label("LEARNED HOVER", titleStyle);
            GUILayout.Label($"{checkpointLabel}  /  {(agent.recoveryV4 ? "Recovery V4" : agent.recoveryV3 ? "Recovery V3" : agent.recoveryPolicy ? "Recovery V2" : "Hover V1")}", textStyle);
            GUILayout.Space(12);
            string status = paused ? "PAUSED" : agent.FlightStopped ? "FLIGHT STOPPED" : IsPushing ? "PUSHING"
                : Settled ? "HOLDING POSITION" : "RECOVERING";
            GUILayout.Label(status, valueStyle);
            if (agent.FlightStopped) GUILayout.Label(agent.StopReason + " — press Reset", textStyle);
            GUILayout.Label($"Target error                 {PositionError:F2} m", textStyle);
            GUILayout.Label($"Speed                          {Speed:F2} m/s", textStyle);
            GUILayout.Label($"Height                          {aircraft.Body.position.y:F2} m", textStyle);
            GUILayout.Label($"Heading {agent.HeadingErrorDegrees:F0}°   Spin {agent.YawRateDegreesPerSecond:F0}°/s", textStyle);
            GUILayout.Label($"Flight time                    {Time.time - started:F1} s", smallStyle);
            GUILayout.Space(12);
            GUI.backgroundColor = accent;
            if (GUILayout.Button("RESET FLIGHT  [R]", buttonStyle, GUILayout.Height(40))) ResetFlight();
            GUI.backgroundColor = background;
            GUILayout.BeginHorizontal();
            if (GUILayout.Button(paused ? "Resume [Space]" : "Pause [Space]", buttonStyle, GUILayout.Height(34))) Pause();
            if (GUILayout.Button("Motors off", buttonStyle, GUILayout.Height(34))) agent.StopFlight("Motors stopped");
            GUILayout.EndHorizontal();
            if (GUILayout.Button("RANDOM RECOVERY  [T]", buttonStyle, GUILayout.Height(34))) RecoveryTrial();
            GUILayout.Space(16);
            GUILayout.Label("PUSH THE DRONE", valueStyle);
            GUILayout.Label($"Strength: {pushForceNewtons:F1} N", textStyle);
            pushForceNewtons = GUILayout.HorizontalSlider(pushForceNewtons, 1f, 10f);
            GUILayout.Label("Each push lasts 0.20 seconds.", smallStyle);
            GUILayout.Space(6);
            GUI.enabled = wasEnabled && !paused && !agent.FlightStopped;
            GUILayout.BeginHorizontal();
            PushButton("Forward [W]", forward); PushButton("Back [S]", -forward);
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            PushButton("Left [A]", -right); PushButton("Right [D]", right);
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            PushButton("Up [E]", Vector3.up); PushButton("Down [Q]", Vector3.down);
            GUILayout.EndHorizontal();
            GUI.enabled = wasEnabled;
            GUILayout.Space(12);
            GUILayout.Label(recovery, textStyle);
            GUILayout.Label($"Peak error during recovery: {peakError:F2} m", smallStyle);
            GUILayout.Label("Recovery: within 15 cm and below 0.10 m/s for 0.5 s.", smallStyle);
            if (agent.recoveryPolicy)
                GUILayout.Label("Also level, heading within 5°, rotation below 0.10 rad/s.", smallStyle);
            GUILayout.Space(12);
            GUILayout.Label("Distance and tilt limits OFF. Ground contact is physical. Reset whenever needed.", smallStyle);
            GUILayout.Label("Frozen neural policy · deterministic actions\nNo training · no PID assistance", smallStyle);
            GUILayout.EndArea();
            GUI.matrix = original;
            GUI.backgroundColor = background;
            GUI.enabled = wasEnabled;
        }

        private void PushButton(string label, Vector3 direction)
        {
            if (GUILayout.Button(label, buttonStyle, GUILayout.Height(36))) Push(direction);
        }

        private void RecoveryTrial()
        {
            pushRemaining = 0;
            measuringRecovery = false;
            paused = false;
            Time.timeScale = 1f;
            agent.StartRecoveryTrial();
            episode = agent.EpisodeNumber;
            started = pushStarted = Time.time;
            settledFor = 0f;
            peakError = PositionError;
            measuringRecovery = true;
            recovery = "Measuring random-pose recovery...";
            Debug.Log($"HOVER_PLAY: Random recovery start; error {peakError:F2} m, " +
                $"up alignment {Vector3.Dot(aircraft.Body.rotation * Vector3.up, Vector3.up):F2}.");
        }

        private void OnApplicationFocus(bool focused) { if (!focused) heldKeys.Clear(); }

        private void EnsureStyles()
        {
            if (panelStyle != null) return;
            panelTexture = new Texture2D(1, 1);
            panelTexture.SetPixel(0, 0, new Color(.035f, .065f, .09f, .96f));
            panelTexture.Apply();
            panelStyle = new GUIStyle(GUI.skin.box) { padding = new RectOffset(18, 18, 16, 16) };
            panelStyle.normal.background = panelTexture;
            titleStyle = new GUIStyle(GUI.skin.label) { fontSize = 24, fontStyle = FontStyle.Bold };
            titleStyle.normal.textColor = Color.white;
            textStyle = new GUIStyle(GUI.skin.label) { fontSize = 15 };
            textStyle.normal.textColor = new Color(.87f, .92f, .95f);
            valueStyle = new GUIStyle(textStyle) { fontStyle = FontStyle.Bold };
            valueStyle.normal.textColor = accent;
            smallStyle = new GUIStyle(GUI.skin.label) { fontSize = 12, wordWrap = true };
            smallStyle.normal.textColor = new Color(.62f, .72f, .78f);
            buttonStyle = new GUIStyle(GUI.skin.button) { fontSize = 15, fontStyle = FontStyle.Bold };
        }

        private void OnDestroy()
        {
            Time.timeScale = previousTimeScale;
            if (marker != null) Destroy(marker.gameObject);
            if (markerMaterial != null) Destroy(markerMaterial);
            if (panelTexture != null) Destroy(panelTexture);
        }
    }
}
