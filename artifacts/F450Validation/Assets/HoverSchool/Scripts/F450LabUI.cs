using UnityEngine;

namespace HoverSchool
{
    [DefaultExecutionOrder(-200)]
    public sealed class F450LabUI : MonoBehaviour
    {
        public F450Physics aircraft;
        public Camera labCamera;
        [Range(1f, 10f)] public float pushForceNewtons = 5f;
        private HoverController hover;
        private Transform targetMarker;
        private Material markerMaterial;
        private Texture2D panelTexture;
        private GUIStyle panelStyle, titleStyle, textStyle, valueStyle, buttonStyle, smallStyle;
        private readonly Color accent = new Color(0.25f, 0.88f, 0.78f);

        private void Awake()
        {
            if (aircraft == null) return;
            var oldPitch = aircraft.GetComponent<PitchController>();
            if (oldPitch != null) oldPitch.enabled = false;
            hover = aircraft.GetComponent<HoverController>();
            if (hover == null) hover = aircraft.gameObject.AddComponent<HoverController>();
            hover.Initialize();
        }

        private void Start()
        {
            if (hover == null) return;
            var marker = new GameObject("Hover target marker");
            targetMarker = marker.transform;
            markerMaterial = new Material(Shader.Find("Sprites/Default"));
            markerMaterial.color = accent;
            var ring = marker.AddComponent<LineRenderer>();
            ring.useWorldSpace = false;
            ring.loop = true;
            ring.widthMultiplier = 0.009f;
            ring.positionCount = 48;
            ring.sharedMaterial = markerMaterial;
            for (int i = 0; i < ring.positionCount; i++)
            {
                float angle = i * Mathf.PI * 2f / ring.positionCount;
                ring.SetPosition(i, new Vector3(Mathf.Cos(angle), 0f, Mathf.Sin(angle)) * 0.32f);
            }
        }

        private void LateUpdate()
        {
            if (aircraft == null || hover == null) return;
            if (targetMarker != null) targetMarker.position = hover.TargetPosition;
            if (labCamera == null) return;
            Vector3 centre = (aircraft.transform.position + hover.TargetPosition) * 0.5f;
            float separation = Vector3.Distance(aircraft.transform.position, hover.TargetPosition);
            Vector3 offset = new Vector3(1.9f, 1.3f, -2.3f) * (1f + Mathf.Min(separation, 6f) * 0.18f);
            float blend = 1f - Mathf.Exp(-4f * Time.deltaTime);
            labCamera.transform.position = Vector3.Lerp(labCamera.transform.position, centre + offset, blend);
            labCamera.transform.LookAt(centre);
        }

        private void OnGUI()
        {
            if (aircraft == null || aircraft.Body == null || hover == null) return;
            EnsureStyles();
            Matrix4x4 previousMatrix = GUI.matrix;
            Color previousBackground = GUI.backgroundColor;
            bool previousEnabled = GUI.enabled;
            float scale = Mathf.Min(Screen.width / 1100f, Screen.height / 760f);
            GUI.matrix = Matrix4x4.TRS(Vector3.zero, Quaternion.identity, Vector3.one * scale);
            GUILayout.BeginArea(new Rect(20f, 20f, 325f, 710f), panelStyle);
            GUILayout.Label("HOVER SCHOOL", titleStyle);
            GUILayout.Label("Push it. Watch it recover.", textStyle);
            GUILayout.Space(14f);
            string state = !hover.IsHolding ? "MOTORS OFF" : hover.IsPushing ? "PUSHING"
                : hover.PositionError < 0.08f && hover.Speed < 0.08f ? "HOLDING POSITION" : "RECOVERING";
            GUILayout.Label(state, valueStyle);
            GUILayout.Space(10f);
            GUILayout.Label($"Distance from target    {hover.PositionError:F2} m", textStyle);
            GUILayout.Label($"Speed                            {hover.Speed:F2} m/s", textStyle);
            GUILayout.Label($"Height                           {aircraft.Body.position.y:F2} m", textStyle);
            GUILayout.Label($"Target height                {hover.TargetPosition.y:F2} m", smallStyle);
            GUILayout.Space(16f);
            GUI.backgroundColor = accent;
            if (GUILayout.Button("RESET HOVER", buttonStyle, GUILayout.Height(40f))) hover.ResetHover();
            GUI.backgroundColor = previousBackground;
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("Hover here", buttonStyle, GUILayout.Height(34f))) hover.HoverHere();
            if (GUILayout.Button("Motors off", buttonStyle, GUILayout.Height(34f))) hover.StopMotors();
            GUILayout.EndHorizontal();
            GUILayout.Space(20f);
            GUILayout.Label("PUSH THE DRONE", valueStyle);
            GUILayout.Label($"Strength: {pushForceNewtons:F1} N", textStyle);
            pushForceNewtons = GUILayout.HorizontalSlider(pushForceNewtons, 1f, 10f);
            GUILayout.Label("Each push lasts 0.20 seconds.", smallStyle);
            GUILayout.Space(8f);
            GUI.enabled = previousEnabled && hover.IsHolding;
            GUILayout.BeginHorizontal();
            PushButton("Forward", hover.ForwardDirection);
            PushButton("Back", -hover.ForwardDirection);
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            PushButton("Left", -hover.RightDirection);
            PushButton("Right", hover.RightDirection);
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            PushButton("Up", Vector3.up);
            PushButton("Down", Vector3.down);
            GUILayout.EndHorizontal();
            GUI.enabled = previousEnabled;
            GUILayout.Space(16f);
            GUILayout.Label("The cyan ring marks the hover point.", smallStyle);
            GUILayout.Label("Reset returns to the starting hover point.\nHover here chooses a new point without\nresetting the drone's motion.", smallStyle);
            if (hover.MotorLimited) GUILayout.Label("Motor thrust limit reached", textStyle);
            GUILayout.Space(12f);
            GUILayout.Label("Conventional controller · estimated aircraft", smallStyle);
            GUILayout.EndArea();
            GUI.matrix = previousMatrix;
            GUI.backgroundColor = previousBackground;
            GUI.enabled = previousEnabled;
        }

        private void PushButton(string label, Vector3 direction)
        {
            if (GUILayout.Button(label, buttonStyle, GUILayout.Height(36f)))
                hover.Push(direction, pushForceNewtons, 0.2f);
        }

        private void EnsureStyles()
        {
            if (panelStyle != null) return;
            panelTexture = new Texture2D(1, 1);
            panelTexture.SetPixel(0, 0, new Color(0.035f, 0.065f, 0.09f, 0.96f));
            panelTexture.Apply();
            panelStyle = new GUIStyle(GUI.skin.box) { padding = new RectOffset(18, 18, 16, 16) };
            panelStyle.normal.background = panelTexture;
            titleStyle = new GUIStyle(GUI.skin.label) { fontSize = 24, fontStyle = FontStyle.Bold };
            titleStyle.normal.textColor = Color.white;
            textStyle = new GUIStyle(GUI.skin.label) { fontSize = 15 };
            textStyle.normal.textColor = new Color(0.87f, 0.92f, 0.95f);
            valueStyle = new GUIStyle(textStyle) { fontStyle = FontStyle.Bold };
            valueStyle.normal.textColor = accent;
            smallStyle = new GUIStyle(GUI.skin.label) { fontSize = 12, wordWrap = true };
            smallStyle.normal.textColor = new Color(0.62f, 0.72f, 0.78f);
            buttonStyle = new GUIStyle(GUI.skin.button) { fontSize = 15, fontStyle = FontStyle.Bold };
        }

        private void OnDestroy()
        {
            if (targetMarker != null) Destroy(targetMarker.gameObject);
            if (markerMaterial != null) Destroy(markerMaterial);
            if (panelTexture != null) Destroy(panelTexture);
        }
    }
}

