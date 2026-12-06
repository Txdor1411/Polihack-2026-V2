using UnityEngine;
using Unity.MLAgents;
using Unity.MLAgents.Actuators;
using Unity.MLAgents.Sensors;

namespace HoverSchool
{
    [RequireComponent(typeof(F450Physics), typeof(Rigidbody))]
    public sealed class DroneAgent : Agent
    {
        [Tooltip("Offline playground only: keep failures visible until manual reset.")]
        public bool interactivePlay;
        [Tooltip("22-observation yaw-hold/recovery contract. Requires an F450RecoveryV2 model.")]
        public bool recoveryPolicy;
        [Tooltip("V3 corrected spin reward and physical ground-contact termination.")]
        public bool recoveryV3;
        [Tooltip("V4: 23 observations, thrust actions and measured-skill curriculum.")]
        public bool recoveryV4;
        public int RecoveryStage { get; private set; }
        public bool FlightStopped { get; private set; }
        public string StopReason { get; private set; }
        public int EpisodeNumber { get; private set; }
        public Vector3 TargetPosition => target;
        public float HeadingErrorDegrees => Vector3.SignedAngle(
            Vector3.ProjectOnPlane(body.rotation * Vector3.forward, Vector3.up), targetForward, Vector3.up);
        public float YawRateDegreesPerSecond => Vector3.Dot(body.angularVelocity, Vector3.up) * Mathf.Rad2Deg;
        public float AngularSpeed => body.angularVelocity.magnitude;
        public Vector3 IntegratedError => integratedError;
        public float RecoveryLevel { get; private set; }
        private F450Physics aircraft;
        private Rigidbody body;
        private GroundContactSensor groundContact;
        private Vector3 target;
        private Quaternion initialRotation;
        private float hoverThrottle;
        private Vector3 targetForward, integratedError, trainingPush;
        private float previousDistance, nextPushTime, pushRemaining;
        private float episodeStarted;
        private readonly float[] previousThrustTargets = new float[4];
        private readonly TrainingHud hud = new TrainingHud();

        public override void Initialize()
        {
            aircraft = GetComponent<F450Physics>();
            body = GetComponent<Rigidbody>();
            groundContact = GetComponent<GroundContactSensor>();
            if ((recoveryV3 || recoveryV4) && groundContact == null)
                groundContact = gameObject.AddComponent<GroundContactSensor>();
            target = body.position;
            initialRotation = body.rotation;
            targetForward = Quaternion.Euler(0f, initialRotation.eulerAngles.y, 0f) * Vector3.forward;
            hoverThrottle = aircraft.BalancedCommand();
            if (Application.isPlaying && Camera.main != null)
                Camera.main.transform.LookAt(target);
        }

        public override void OnEpisodeBegin()
        {
            FlightStopped = false;
            StopReason = null;
            EpisodeNumber++;
            if (groundContact != null) groundContact.ResetContact();
            hud.BeginEpisode();
            body.position = target + Random.insideUnitSphere * 0.15f;
            body.rotation = initialRotation * Quaternion.Euler(Random.Range(-5f, 5f), 0f, Random.Range(-5f, 5f));
            body.linearVelocity = Vector3.zero;
            body.angularVelocity = Vector3.zero;
            if (recoveryPolicy && !interactivePlay)
            {
                if (recoveryV4 && Academy.Instance.IsCommunicatorOn &&
                    Academy.Instance.EnvironmentParameters.GetWithDefault("v4_wrapper", 0f) != 4f)
                    throw new System.InvalidOperationException("V4 requires Train-Recovery-In-Unity.cmd / train_with_hud.py for its measured-skill curriculum.");
                RecoveryLevel = Mathf.Clamp01(Academy.Instance.EnvironmentParameters.GetWithDefault("recovery_level", 0f));
                RecoveryStage = Mathf.Clamp(Mathf.RoundToInt(Academy.Instance.EnvironmentParameters
                    .GetWithDefault("recovery_stage", 0f)), 0, 5);
                var reset = recoveryV4 ? HoverRecoveryV4.SampleReset(target, initialRotation, RecoveryStage)
                    : RecoveryTask.SampleReset(target, initialRotation, RecoveryLevel);
                if (recoveryV4) MaxStep = Mathf.RoundToInt(HoverRecoveryV4.Duration(RecoveryStage) / Time.fixedDeltaTime);
                body.position = reset.position;
                body.rotation = reset.rotation;
                body.linearVelocity = reset.velocity;
                body.angularVelocity = reset.angularVelocity;
            }
            integratedError = Vector3.zero;
            previousDistance = Vector3.Distance(body.position, target);
            pushRemaining = 0f;
            episodeStarted = Time.time;
            nextPushTime = recoveryPolicy ? Time.time + Random.Range(4f, 8f) : float.PositiveInfinity;
            aircraft.SetAll(hoverThrottle, true);
            for (int i = 0; i < 4; i++) previousThrustTargets[i] = aircraft.MotorThrustN(i) / aircraft.maximumThrustPerMotorN;
            body.WakeUp();
        }

        public override void CollectObservations(VectorSensor sensor)
        {
            Quaternion worldToBody = Quaternion.Inverse(body.rotation);
            sensor.AddObservation(worldToBody * (target - body.position) / (recoveryPolicy ? 5f : 2f));
            sensor.AddObservation(worldToBody * body.linearVelocity / (recoveryPolicy ? 5f : 3f));
            sensor.AddObservation(worldToBody * Vector3.up);
            sensor.AddObservation(worldToBody * body.angularVelocity / (recoveryPolicy ? 10f : 6f));
            for (int i = 0; i < 4; i++)
                sensor.AddObservation(aircraft.Command(i));
            if (recoveryPolicy)
            {
                sensor.AddObservation(worldToBody * targetForward);
                if (recoveryV4)
                    for (int i = 0; i < 4; i++) sensor.AddObservation(aircraft.MotorThrustN(i) / aircraft.maximumThrustPerMotorN);
                else sensor.AddObservation(worldToBody * integratedError / 2f);
            }
        }

        private void FixedUpdate()
        {
            if (!recoveryPolicy || body == null || FlightStopped) return;
            if (!recoveryV4) integratedError = RecoveryTask.IntegrateError(integratedError, target - body.position,
                body.linearVelocity.magnitude, Vector3.Dot(body.rotation * Vector3.up, Vector3.up), Time.fixedDeltaTime);
            if (interactivePlay || (recoveryV4 ? RecoveryStage < 2 : RecoveryLevel <= 0f)) return;
            // Leave a seven-second quiet assessment window at the end of V4 episodes.
            if (recoveryV4 && Time.time - episodeStarted >= HoverRecoveryV4.Duration(RecoveryStage) - 7f) return;
            if (Time.time >= nextPushTime)
            {
                trainingPush = Random.onUnitSphere * (recoveryV4
                    ? Random.Range(.5f, HoverRecoveryV4.PushForce(RecoveryStage)) : Random.Range(1f, 10f * RecoveryLevel));
                pushRemaining = .2f;
                nextPushTime = Time.time + Random.Range(4f, 8f);
            }
            if (pushRemaining > 0f)
            {
                float duration = Mathf.Min(Time.fixedDeltaTime, pushRemaining);
                body.AddForce(trainingPush * (duration / Time.fixedDeltaTime), ForceMode.Force);
                pushRemaining = Mathf.Max(0f, pushRemaining - duration);
            }
        }

        public override void OnActionReceived(ActionBuffers actions)
        {
            if (interactivePlay && FlightStopped)
            {
                aircraft.SetAll(0f);
                return;
            }
            float distance = Vector3.Distance(body.position, target);
            float upright = Vector3.Dot(body.rotation * Vector3.up, Vector3.up);
            float speed = body.linearVelocity.magnitude;
            hud.SampleSpeed(speed);
            var stats = Academy.Instance.StatsRecorder;
            stats.Add("Hover/Speed (m per s)", speed);
            stats.Add("Hover/Target error (m)", distance);
            stats.Add("Hover/Fraction within 15 cm and below 0.1 m per s",
                distance <= 0.15f && speed <= 0.1f ? 1f : 0f);
            if (recoveryPolicy)
            {
                stats.Add("Recovery/Heading error (deg)", Mathf.Abs(HeadingErrorDegrees));
                stats.Add("Recovery/Yaw rate (deg per s)", Mathf.Abs(YawRateDegreesPerSecond));
                stats.Add("Recovery/Angular speed (rad per s)", AngularSpeed);
                stats.Add("Recovery/Curriculum level", RecoveryLevel);
                stats.Add("Recovery/Settled fraction", upright > .98f && distance <= .15f && speed <= .1f
                    && Mathf.Abs(HeadingErrorDegrees) <= 5f && AngularSpeed <= .1f ? 1f : 0f);
            }
            if (recoveryV4)
            {
                stats.Add("V4/Stage", RecoveryStage);
                stats.Add("V4/Vertical speed magnitude (m per s)", Mathf.Abs(body.linearVelocity.y));
            }
            string failure = recoveryV3 || recoveryV4
                ? HoverRecoveryV3.Failure(interactivePlay, groundContact != null && groundContact.TouchedGround,
                    body.position, body.linearVelocity, body.angularVelocity, distance, upright)
                : RecoveryTask.Failure(interactivePlay, recoveryPolicy, body.position,
                    body.linearVelocity, body.angularVelocity, distance, upright);
            if (failure != null)
            {
                if (recoveryV3 || recoveryV4)
                {
                    stats.Add("Recovery/Ground contact endings", failure == "Ground contact" ? 1f : 0f);
                    if (failure == "Ground contact") stats.Add("Recovery/Contact centre height (m)", body.position.y);
                }
                float penalty = recoveryV4 ? -10f : -1f;
                AddReward(penalty);
                hud.RecordReward(penalty, failure);
                if (interactivePlay) StopFlight(failure);
                else EndEpisode();
                return;
            }

            // Each output adjusts one simulated motor around its nominal hover throttle.
            float thrustChangeSquared = 0f;
            for (int i = 0; i < 4; i++)
            {
                if (recoveryV4)
                {
                    float thrust = HoverRecoveryV4.Thrust(actions.ContinuousActions[i],
                        aircraft.massKg * Physics.gravity.magnitude / 4f, aircraft.maximumThrustPerMotorN);
                    float normalized = thrust / aircraft.maximumThrustPerMotorN;
                    thrustChangeSquared += Mathf.Pow((normalized - previousThrustTargets[i]) / .04f, 2);
                    previousThrustTargets[i] = normalized;
                    aircraft.SetCommand(i, aircraft.CommandForThrust(thrust));
                }
                else aircraft.SetCommand(i, recoveryPolicy ? RecoveryTask.MotorCommand(actions.ContinuousActions[i], hoverThrottle)
                    : hoverThrottle + 0.18f * Mathf.Clamp(actions.ContinuousActions[i], -1f, 1f));
            }

            // Half credit for each component at its characteristic distance or speed.
            float positionRatio = distance / 0.35f;
            float speedRatio = speed / 0.15f;
            float nearTarget = 1f / (1f + positionRatio * positionRatio);
            float still = 1f / (1f + speedRatio * speedRatio);
            float reward = Time.fixedDeltaTime * (nearTarget * (0.30f + 0.65f * still) + 0.05f * upright);
            if (recoveryPolicy)
            {
                float heading = Vector3.Dot(body.rotation * Vector3.forward, targetForward);
                float rate = recoveryV4
                    ? HoverRecoveryV4.RewardRate(target - body.position, body.linearVelocity,
                        upright, heading, AngularSpeed, thrustChangeSquared)
                    : recoveryV3
                    ? HoverRecoveryV3.RewardRate(distance, speed, upright, heading, AngularSpeed)
                    : RecoveryTask.RewardRate(distance, speed, upright, heading, AngularSpeed);
                reward = Time.fixedDeltaTime * rate
                    + (recoveryV4 ? 0f : .30f * Mathf.Clamp(previousDistance - distance, -.25f, .25f));
                previousDistance = distance;
            }
            AddReward(reward);
            hud.RecordReward(reward);
        }

        public void StopFlight(string reason)
        {
            if (!interactivePlay) return;
            FlightStopped = true;
            StopReason = reason;
            aircraft.SetAll(0f);
            Debug.Log("HOVER_PLAY: Flight stopped: " + reason);
        }

        public void StartRecoveryTrial()
        {
            if (!interactivePlay) return;
            EndEpisode();
            // An airborne stress test with room to turn upright; target remains fixed.
            body.position = target + new Vector3(Random.Range(-5f, 5f), Random.Range(6f, 10f), Random.Range(-5f, 5f));
            body.rotation = Random.rotationUniform;
            body.linearVelocity = Random.insideUnitSphere * 2f;
            body.angularVelocity = Random.insideUnitSphere * 3f;
            integratedError = Vector3.zero;
            previousDistance = Vector3.Distance(body.position, target);
            body.WakeUp();
        }

        private void Update() { if (!interactivePlay) hud.PollTrainer(); }

        private void OnGUI()
        {
            if (body == null || interactivePlay) return;
            hud.Draw(Academy.Instance.IsCommunicatorOn, body.position.y,
                body.linearVelocity.magnitude, Vector3.Distance(body.position, target));
        }
    }
}
