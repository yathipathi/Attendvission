import {FaceLandmarker, FilesetResolver} from "@mediapipe/tasks-vision";

export async function loadExpressions() {
  const files = await FilesetResolver.forVisionTasks("/assets/face");
  return FaceLandmarker.createFromOptions(files, {
    baseOptions: {modelAssetPath: "/assets/face/face.task"},
    outputFaceBlendshapes: true, numFaces: 2
  });
}
