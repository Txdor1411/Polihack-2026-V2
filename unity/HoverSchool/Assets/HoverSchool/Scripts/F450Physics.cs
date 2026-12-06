using UnityEngine;

namespace HoverSchool
{
    [RequireComponent(typeof(Rigidbody))]
    public sealed class F450Physics : MonoBehaviour
    {
        [Header("Estimated aircraft - replace with measurements")]
        [Min(0.1f)] public float massKg = 0.80f;
        [Min(0.3f)] public float motorDiagonalMetres = 0.45f;
        public Vector3 centreOfMassMetres = new Vector3(0f, -0.005f, 0f);
        [Tooltip("Estimated principal moments about COM, kg m^2. X/Z tilt; Y yaw.")]
        public Vector3 inertiaKgM2 = new Vector3(0.010f, 0.019f, 0.010f);

        [Header("Comparable motor data - not a calibration of this aircraft")]
        [Tooltip("HAWK'S WORK 2212 920KV, 1045 prop, 11.1V: 680 gram-force at full command.")]
        [Min(0.01f)] public float maximumThrustPerMotorN = 6.668522f;
        [Tooltip("Unmeasured first-order thrust response time constant, seconds.")]
        [Min(0f)] public float motorTimeConstantSeconds = 0.08f;
        [Tooltip("Unmeasured reaction torque / thrust ratio, metres.")]
        [Min(0f)] public float reactionTorquePerThrustMetres = 0.01f;
        [Tooltip("Unmeasured linear drag coefficient, N / (m/s).")]
        [Min(0f)] public float linearDrag = 0.08f;
        [Tooltip("Unmeasured angular drag coefficient, Nm / (rad/s).")]
        [Min(0f)] public float angularDrag = 0.002f;

        [Header("Air resistance - estimated, not measured")]
        [Tooltip("Air density in kg/m^3. Set to zero to disable quadratic drag.")]
        [Min(0f)] public float airDensityKgM3 = 1.225f;
        [Tooltip("Effective Cd * area in m^2 along body X/right, Y/up, Z/forward. Provisional estimates, not propeller disc areas.")]
        public Vector3 dragAreaM2 = new Vector3(0.035f, 0.080f, 0.035f);
        [Tooltip("Air velocity in world coordinates, m/s. Zero means still air.")]
        public Vector3 windVelocityWorld = Vector3.zero;

        [Header("Manual commands: FL, FR, BR, BL (simulation order only)")]
        [Range(0f, 1f)] public float frontLeft;
        [Range(0f, 1f)] public float frontRight;
        [Range(0f, 1f)] public float backRight;
        [Range(0f, 1f)] public float backLeft;
        public Transform[] propellerVisuals = new Transform[4];

        private Rigidbody body;
        private readonly float[] thrust = new float[4];
        private Vector3 startPosition;
        private Quaternion startRotation;
        private static readonly float[] ReactionSigns = { 1f, -1f, 1f, -1f };

        public Rigidbody Body => body;
        public float TotalThrustN => thrust[0] + thrust[1] + thrust[2] + thrust[3];
        public float MotorThrustN(int index) => thrust[index];
        public float AirspeedMps => body == null ? 0f : (body.linearVelocity - windVelocityWorld).magnitude;

        private void Awake()
        {
            InitializeBody();
            startPosition = body.position;
            startRotation = body.rotation;
        }

        public void InitializeBody()
        {
            body = GetComponent<Rigidbody>();
            body.mass = massKg;
            body.useGravity = true;
            body.isKinematic = false;
            body.linearDamping = 0f;
            body.angularDamping = 0f;
            body.centerOfMass = centreOfMassMetres;
            body.inertiaTensorRotation = Quaternion.identity;
            body.inertiaTensor = inertiaKgM2;
        }

        // Body coordinates: +X right, +Y up, +Z forward. All distances are metres.
        public Vector3 MotorPosition(int index)
        {
            float offset = motorDiagonalMetres / (2f * Mathf.Sqrt(2f));
            switch (index)
            {
                case 0: return new Vector3(-offset, 0.055f, offset);
                case 1: return new Vector3(offset, 0.055f, offset);
                case 2: return new Vector3(offset, 0.055f, -offset);
                default: return new Vector3(-offset, 0.055f, -offset);
            }
        }

        public float Command(int index)
        {
            switch (index)
            {
                case 0: return Mathf.Clamp01(frontLeft);
                case 1: return Mathf.Clamp01(frontRight);
                case 2: return Mathf.Clamp01(backRight);
                default: return Mathf.Clamp01(backLeft);
            }
        }

        public void SetCommand(int index, float value)
        {
            value = Mathf.Clamp01(value);
            switch (index)
            {
                case 0: frontLeft = value; break;
                case 1: frontRight = value; break;
                case 2: backRight = value; break;
                case 3: backLeft = value; break;
            }
        }

        // Measured reference points: 50%=210gf, 75%=420gf, 100%=680gf.
        // Interpolation is linear above 50%; the unmeasured lower region is quadratic.
        public float ThrustAtCommand(float command)
        {
            float u = Mathf.Clamp01(command);
            float normalized = u <= 0.5f
                ? (210f / 680f) * Mathf.Pow(u / 0.5f, 2f)
                : u <= 0.75f
                    ? Mathf.Lerp(210f / 680f, 420f / 680f, (u - 0.5f) / 0.25f)
                    : Mathf.Lerp(420f / 680f, 1f, (u - 0.75f) / 0.25f);
            return normalized * maximumThrustPerMotorN;
        }

        public float BalancedCommand()
        {
            return CommandForThrust(massKg * Physics.gravity.magnitude / 4f);
        }

        public float CommandForThrust(float target)
        {
            target = Mathf.Clamp(target, 0f, maximumThrustPerMotorN);
            float low = 0f, high = 1f;
            for (int i = 0; i < 24; i++)
            {
                float mid = (low + high) * 0.5f;
                if (ThrustAtCommand(mid) < target) low = mid;
                else high = mid;
            }
            return (low + high) * 0.5f;
        }

        public void SetAll(float command, bool preSpin = false)
        {
            for (int i = 0; i < 4; i++)
            {
                SetCommand(i, command);
                if (preSpin) thrust[i] = ThrustAtCommand(command);
            }
        }

        public void ResetExperiment(bool balanced)
        {
            InitializeBody();
            body.position = startPosition;
            body.rotation = startRotation;
            body.linearVelocity = Vector3.zero;
            body.angularVelocity = Vector3.zero;
            SetAll(balanced ? BalancedCommand() : 0f, true);
            body.WakeUp();
        }

        private void FixedUpdate() => StepForces(Time.fixedDeltaTime);

        public Vector3 AirDragForce(Vector3 velocityWorld, Quaternion bodyRotation)
        {
            Vector3 relativeVelocity = velocityWorld - windVelocityWorld;
            Vector3 localVelocity = Quaternion.Inverse(bodyRotation) * relativeVelocity;
            // Body-axis approximation: F_i = -0.5 * rho * CdA_i * v_i * abs(v_i).
            // Positive coefficients always remove energy relative to the surrounding air.
            Vector3 localDrag = -0.5f * Mathf.Max(0f, airDensityKgM3) * new Vector3(
                Mathf.Max(0f, dragAreaM2.x) * localVelocity.x * Mathf.Abs(localVelocity.x),
                Mathf.Max(0f, dragAreaM2.y) * localVelocity.y * Mathf.Abs(localVelocity.y),
                Mathf.Max(0f, dragAreaM2.z) * localVelocity.z * Mathf.Abs(localVelocity.z));
            return bodyRotation * localDrag - Mathf.Max(0f, linearDrag) * relativeVelocity;
        }

        public void StepForces(float deltaTime)
        {
            if (body == null) InitializeBody();
            float response = motorTimeConstantSeconds <= 0f
                ? 1f : 1f - Mathf.Exp(-deltaTime / motorTimeConstantSeconds);
            for (int i = 0; i < 4; i++)
            {
                thrust[i] = Mathf.Lerp(thrust[i], ThrustAtCommand(Command(i)), response);
                Vector3 worldUp = body.rotation * Vector3.up;
                Vector3 worldMount = body.position + body.rotation * MotorPosition(i);
                // Off-centre lift generates roll/pitch through the physics engine.
                body.AddForceAtPosition(worldUp * thrust[i], worldMount, ForceMode.Force);
                // Alternating rotor directions generate opposing yaw reaction torques.
                body.AddTorque(worldUp * (ReactionSigns[i] * thrust[i] * reactionTorquePerThrustMetres), ForceMode.Force);
            }
            body.AddForce(AirDragForce(body.linearVelocity, body.rotation), ForceMode.Force);
            body.AddTorque(-body.angularVelocity * angularDrag, ForceMode.Force);
        }

        private void Update()
        {
            for (int i = 0; i < 4; i++)
                if (propellerVisuals.Length > i && propellerVisuals[i] != null)
                    // Visual animation only: this angle is not an RPM measurement/model.
                    propellerVisuals[i].Rotate(Vector3.up, -ReactionSigns[i] * Command(i) * 2400f * Time.deltaTime, Space.Self);
        }
    }
}
