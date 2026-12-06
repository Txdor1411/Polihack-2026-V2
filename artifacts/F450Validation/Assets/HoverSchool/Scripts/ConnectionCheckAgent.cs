using Unity.MLAgents;
using Unity.MLAgents.Actuators;
using Unity.MLAgents.Sensors;
using UnityEngine;

namespace HoverSchool
{
    /// <summary>
    /// A one-axis target task for checking the trainer connection, resets and exports.
    /// This deliberately has no quadcopter physics and is not a flight controller.
    /// </summary>
    public sealed class ConnectionCheckAgent : Agent
    {
        public Transform targetMarker;
        private float target;
        private int completedEpisodes;

        public override void OnEpisodeBegin()
        {
            transform.localPosition = new Vector3(Random.Range(-4f, 4f), 0.35f, 0f);
            target = Random.Range(-0.8f, 0.8f);
            if (targetMarker != null)
                targetMarker.localPosition = new Vector3(target * 4f, 0.04f, 0f);
            completedEpisodes++;
        }

        public override void CollectObservations(VectorSensor sensor)
        {
            sensor.AddObservation(transform.localPosition.x / 4f);
            sensor.AddObservation(target);
        }

        public override void OnActionReceived(ActionBuffers actions)
        {
            var position = transform.localPosition;
            position.x = Mathf.Clamp(position.x + Mathf.Clamp(actions.ContinuousActions[0], -1f, 1f) * 0.2f, -4f, 4f);
            transform.localPosition = position;
            float error = Mathf.Abs(position.x / 4f - target);
            AddReward(-0.01f * error);
            if (error < 0.05f)
            {
                AddReward(1f);
                EndEpisode();
            }
        }

        public override void Heuristic(in ActionBuffers actionsOut)
        {
            // A hand-written baseline when no Python trainer/model is connected.
            var actions = actionsOut.ContinuousActions;
            actions[0] = Mathf.Clamp((target - transform.localPosition.x / 4f) * 8f, -1f, 1f);
        }

        private void OnGUI()
        {
            GUI.color = Color.white;
            GUI.Box(new Rect(20, 20, 510, 100), "");
            GUI.Label(new Rect(35, 30, 480, 25), "HOVER SCHOOL  /  CONNECTION CHECK");
            GUI.Label(new Rect(35, 57, 480, 25), "2 observations  /  1 action  /  episode " + completedEpisodes);
            GUI.Label(new Rect(35, 82, 480, 25), "Diagnostic task only. No quadcopter flight policy yet.");
        }
    }
}
