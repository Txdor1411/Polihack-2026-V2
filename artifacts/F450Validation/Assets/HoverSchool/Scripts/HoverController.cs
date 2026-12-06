using UnityEngine;

namespace HoverSchool
{
    [DefaultExecutionOrder(-50)]
    [RequireComponent(typeof(F450Physics))]
    public sealed class HoverController : MonoBehaviour
    {
        [Header("Hover point")]
        public bool startHovering = true;
        [Min(0.5f)] public float hoverHeight = 2f;
        [SerializeField] private Vector3 targetPosition;

        [Header("Position and velocity feedback")]
        [Min(0f)] public float horizontalPositionGain = 1.5f;
        [Min(0f)] public float horizontalVelocityGain = 2.2f;
        [Min(0f)] public float verticalPositionGain = 4f;
        [Min(0f)] public float verticalVelocityGain = 3f;
        [Min(0.1f)] public float maximumHorizontalAcceleration = 4f;
        [Min(0.1f)] public float maximumVerticalAcceleration = 5f;
        [Range(5f, 40f)] public float maximumTiltDegrees = 25f;

        [Header("Attitude feedback (angular acceleration gains)")]
        [Min(0f)] public float tiltProportionalGain = 36f;
        [Min(0f)] public float tiltDerivativeGain = 10f;
        [Min(0f)] public float yawProportionalGain = 9f;
        [Min(0f)] public float yawDerivativeGain = 6f;

        private F450Physics aircraft;
        private Rigidbody body;
        private PitchController pitchExercise;
        private Vector3 homePosition;
        private Quaternion homeRotation;
        private float targetYaw;
        private bool initialized;
        private Vector3 pushForce;
        private float pushTimeRemaining;
        private readonly float[] motorForces = new float[4];
        private readonly float[] tiltChanges = new float[4];
        private static readonly float[] YawSigns = { 1f, -1f, 1f, -1f };

        public bool IsHolding { get; private set; }
        public Vector3 TargetPosition => targetPosition;
        public float PositionError => body == null ? 0f : Vector3.Distance(body.position, targetPosition);
        public float Speed => body == null ? 0f : body.linearVelocity.magnitude;
        public bool IsPushing => pushTimeRemaining > 0f;
        public bool MotorLimited { get; private set; }
        public Vector3 ForwardDirection => Quaternion.Euler(0f, targetYaw, 0f) * Vector3.forward;
        public Vector3 RightDirection => Quaternion.Euler(0f, targetYaw, 0f) * Vector3.right;

        private void Awake() => Initialize();
        private void Start() { if (startHovering) ResetHover(); }

        public void Initialize()
        {
            if (initialized) return;
            aircraft = GetComponent<F450Physics>();
            if (aircraft.Body == null) aircraft.InitializeBody();
            body = aircraft.Body;
            pitchExercise = GetComponent<PitchController>();
            homePosition = body.position;
            homePosition.y = Mathf.Max(0.5f, hoverHeight);
            targetYaw = body.rotation.eulerAngles.y;
            homeRotation = Quaternion.Euler(0f, targetYaw, 0f);
            targetPosition = homePosition;
            initialized = true;
            DisablePitchExercise();
        }

        public void ResetHover()
        {
            Initialize();
            enabled = true;
            DisablePitchExercise();
            homePosition.y = Mathf.Max(0.5f, hoverHeight);
            body.position = homePosition;
            body.rotation = homeRotation;
            body.linearVelocity = Vector3.zero;
            body.angularVelocity = Vector3.zero;
            targetPosition = homePosition;
            targetYaw = homeRotation.eulerAngles.y;
            pushForce = Vector3.zero;
            pushTimeRemaining = 0f;
            MotorLimited = false;
            IsHolding = true;
            aircraft.SetAll(aircraft.BalancedCommand(), true);
            body.WakeUp();
        }

        public void HoverHere()
        {
            Initialize();
            enabled = true;
            DisablePitchExercise();
            targetPosition = body.position;
            targetPosition.y = Mathf.Max(0.5f, targetPosition.y);
            targetYaw = body.rotation.eulerAngles.y;
            IsHolding = true;
            body.WakeUp();
        }

        public void StopMotors()
        {
            Initialize();
            IsHolding = false;
            pushTimeRemaining = 0f;
            pushForce = Vector3.zero;
            aircraft.SetAll(0f);
        }

        public void Push(Vector3 worldDirection, float forceNewtons, float durationSeconds = 0.2f)
        {
            Initialize();
            if (!IsHolding || worldDirection.sqrMagnitude < 0.0001f) return;
            pushForce = worldDirection.normalized * Mathf.Max(0f, forceNewtons);
            pushTimeRemaining = Mathf.Max(0f, durationSeconds);
            body.WakeUp();
        }

        private void FixedUpdate() => StepControl(Time.fixedDeltaTime);

        public void StepControl(float deltaTime)
        {
            Initialize();
            DisablePitchExercise();
            if (!IsHolding) return;
            if (pushTimeRemaining > 0f && deltaTime > 0f)
            {
                float duration = Mathf.Min(deltaTime, pushTimeRemaining);
                body.AddForce(pushForce * (duration / deltaTime), ForceMode.Force);
                pushTimeRemaining = Mathf.Max(0f, pushTimeRemaining - duration);
            }

            Vector3 error = targetPosition - body.position;
            Vector3 velocity = body.linearVelocity;
            Vector3 horizontalAcceleration = new Vector3(
                horizontalPositionGain * error.x - horizontalVelocityGain * velocity.x,
                0f,
                horizontalPositionGain * error.z - horizontalVelocityGain * velocity.z);
            horizontalAcceleration = Vector3.ClampMagnitude(horizontalAcceleration, maximumHorizontalAcceleration);
            float verticalAcceleration = Mathf.Clamp(
                verticalPositionGain * error.y - verticalVelocityGain * velocity.y,
                -maximumVerticalAcceleration, maximumVerticalAcceleration);
            float upwardAcceleration = Mathf.Max(0.5f, verticalAcceleration - Physics.gravity.y);
            float tiltAccelerationLimit = upwardAcceleration * Mathf.Tan(maximumTiltDegrees * Mathf.Deg2Rad);
            horizontalAcceleration = Vector3.ClampMagnitude(horizontalAcceleration, tiltAccelerationLimit);

            Vector3 desiredForce = body.mass * (horizontalAcceleration + Vector3.up * upwardAcceleration);
            Vector3 desiredUp = desiredForce.normalized;
            Vector3 desiredForward = Vector3.ProjectOnPlane(ForwardDirection, desiredUp).normalized;
            Quaternion desiredRotation = Quaternion.LookRotation(desiredForward, desiredUp);
            Quaternion errorRotation = Quaternion.Inverse(body.rotation) * desiredRotation;
            if (errorRotation.w < 0f)
                errorRotation = new Quaternion(-errorRotation.x, -errorRotation.y, -errorRotation.z, -errorRotation.w);
            errorRotation.ToAngleAxis(out float angleDegrees, out Vector3 axis);
            Vector3 attitudeError = angleDegrees < 0.0001f ? Vector3.zero : axis * (angleDegrees * Mathf.Deg2Rad);
            Vector3 angularVelocity = Quaternion.Inverse(body.rotation) * body.angularVelocity;
            Vector3 angularAcceleration = new Vector3(
                tiltProportionalGain * attitudeError.x - tiltDerivativeGain * angularVelocity.x,
                yawProportionalGain * attitudeError.y - yawDerivativeGain * angularVelocity.y,
                tiltProportionalGain * attitudeError.z - tiltDerivativeGain * angularVelocity.z);
            // F450Physics defines diagonal principal inertia in the body frame.
            Vector3 requestedTorque = Vector3.Scale(body.inertiaTensor, angularAcceleration);
            // Compensate tilted lift so braking does not sacrifice altitude.
            float upwardFraction = Mathf.Max(0.25f, (body.rotation * Vector3.up).y);
            AllocateMotors(desiredForce.y / upwardFraction, requestedTorque);
        }

        private void AllocateMotors(float collective, Vector3 torque)
        {
            float maximum = aircraft.maximumThrustPerMotorN;
            float baseForce = Mathf.Clamp(collective / 4f, 0f, maximum * 0.9f);
            float arm = aircraft.MotorPosition(0).z;
            float pitch = torque.x / (4f * arm);
            float roll = torque.z / (4f * arm);
            tiltChanges[0] = -pitch - roll;
            tiltChanges[1] = -pitch + roll;
            tiltChanges[2] = pitch + roll;
            tiltChanges[3] = pitch - roll;
            float tiltScale = 1f;
            for (int i = 0; i < 4; i++)
                tiltScale = Mathf.Min(tiltScale, AvailableScale(baseForce, tiltChanges[i], maximum));
            for (int i = 0; i < 4; i++) motorForces[i] = baseForce + tiltChanges[i] * tiltScale;
            float yaw = aircraft.reactionTorquePerThrustMetres > 0.00001f
                ? torque.y / (4f * aircraft.reactionTorquePerThrustMetres) : 0f;
            float yawScale = 1f;
            for (int i = 0; i < 4; i++)
                yawScale = Mathf.Min(yawScale, AvailableScale(motorForces[i], YawSigns[i] * yaw, maximum));
            MotorLimited = tiltScale < 0.999f || yawScale < 0.999f || collective > maximum * 3.6f;
            for (int i = 0; i < 4; i++)
            {
                motorForces[i] = Mathf.Clamp(motorForces[i] + YawSigns[i] * yaw * yawScale, 0f, maximum);
                aircraft.SetCommand(i, aircraft.CommandForThrust(motorForces[i]));
            }
        }

        private static float AvailableScale(float force, float change, float maximum)
        {
            if (change > 0.000001f) return Mathf.Clamp01((maximum - force) / change);
            if (change < -0.000001f) return Mathf.Clamp01(force / -change);
            return 1f;
        }

        private void DisablePitchExercise()
        {
            if (pitchExercise != null && pitchExercise.enabled) pitchExercise.enabled = false;
        }

        private void OnDisable()
        {
            IsHolding = false;
            pushTimeRemaining = 0f;
            if (aircraft != null) aircraft.SetAll(0f);
        }
    }
}
