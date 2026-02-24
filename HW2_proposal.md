# Multimodal AI (MAS.S60, 6.S985) Project Proposal
**Team Members**: Pavel Tkachyk and Zuansah Munggaran
**Github Repository**: https://github.com/Pavel-Tk/mass-construction-multimodal

## 1. Abstract and Introduction

**Abstract**
Construction cost estimation is traditionally an arduous, manual process prone to subjective errors and incomplete information. While machine learning has been applied to this domain, existing methods largely rely on tabular or textual data in isolation, ignoring the rich visual and spatial context of construction sites. We propose a multimodal machine learning approach that fuses property descriptions (text), financial and logistical metadata (tabular), and satellite/street-view imagery (visual) to predict construction project costs. Using a novel dataset of Massachusetts construction projects, our dual-view learning model aims to demonstrate that incorporating visual context significantly reduces estimation variance compared to single-modality baselines.

**Introduction**
Accurate construction cost prediction is a fundamental challenge in urban development, public infrastructure planning, and real estate. Traditional cost estimation relies heavily on historical databases and expert judgment, which often fail to account for site-specific spatial constraints or complex architectural features. This results in billion-dollar budget overruns globally. Developing an automated, data-driven cost estimation system has immense **broad impact**: it can optimize public spending, reduce financial risks for contractors, and democratize access to accurate budgeting for smaller firms. 

From a scientific perspective, the **intellectual merit** of this research lies in tackling the complexities of multimodal fusion in a domain with heterogeneous data. Construction project data is inherently noisy and wide-ranging (from $100 local permits to $1.3B federal facilities). Aligning short textual descriptions with high-dimensional visual features (aerial imagery of building footprints) and tabular data (zoning, flood risks) requires advanced cross-modal reasoning and robust architectures capable of handling missing modalities.

## 2. Related Work

Prior research on construction cost estimation and urban development forecasting can be grouped into three major themes. 

**Category 1: Traditional Machine Learning in Construction Cost Estimation**
Early AI adoption in construction focused on structured historical data using traditional ML.
[1] Jafarzadeh et al. explored Artificial Neural Networks (ANNs) for predicting seismic retrofit costs, showing superiority over linear regression.
[2] Sonmez (2004) utilized regression analysis and neural networks for conceptual cost estimation of building projects.
[3] Wang et al. (2012) employed Support Vector Machines (SVM) for bridge construction costs.
[4] Elfaki et al. (2014) summarized various machine learning approaches, noting a heavy reliance on tabular historical data.
*Limitation*: These works ignore unstructured text and visual data natively present in construction planning.

**Category 2: Deep Learning and Text-Mining in Construction**
Recent studies began incorporating unstructured project descriptions. 
[5] Williams et al. applied Natural Language Processing (NLP) to tender documents to forecast project risks and costs.
[6] Moon et al. used ensemble learning (Random Forest, XGBoost) combined with text mining from bidding documents to improve prediction accuracy.
[7] Li et al. proposed using transformer-based models (BERT) to extract features from construction daily reports.
*Limitation*: While utilizing text, these models lack spatial and visual understanding of the physical site.

**Category 3: Satellite Imagery for Urban Development**
Remote sensing has revolutionized urban mapping, though rarely applied directly to financial cost prediction.
[8] Wurm et al. used optical satellite imagery and convolutional neural networks (CNNs) for building footprint extraction and slum mapping.
[9] Zhu et al. (2017) utilized deep learning on remote sensing data to classify land use and monitor urban expansion.
[10] SpaceNet challenges have spurred models like Siamese networks for tracking building footprint changes over time (e.g., Van Etten et al.).
[11] Sun et al. explored multi-view imagery (satellite and street view) to assess urban visual appearance and property values.
*Limitation*: These models excel at classification and segmentation but aren't chained with financial modeling or project-level textual data.

**Deep Dive into Closest Papers**
Two papers are particularly close to our proposed work:
1. **Multimodal Property Value Prediction (e.g., Law et al., 2019)**: This paper used street-view images, satellite images, and tabular data to predict housing prices in London. **Differentiation**: While they predict existing residential property values, our work focuses on *predicting the cost of net-new construction and renovations* based on bidding documents and site condition imagery.
2. **"Deep Learning for Conceptual Construction Cost Estimation" (e.g., Ahn et al., 2022)**: This work used 2D CAD drawings and tabular data to estimate costs using CNNs. **Differentiation**: We use widely available, real-world remote sensing (satellite/street view) instead of proprietary CAD drawings, making our approach highly scalable and integrating text descriptions via transformers.

## 3. Research Ideas

Based on the limitations identified above, we propose the following research ideas for the semester:

1. **Multimodal Fusion for Cost Estimation**: We propose a novel architecture that combines a pre-trained language model (e.g., BERT) for project descriptions, a Convolutional Neural Network (e.g., ResNet50/ViT) for satellite/street-view imagery, and a dense network for spatial/tabular data. The novel aspect is applying cross-modal attention to construction data, allowing the model to weigh visual features (e.g., site density) against textual features (e.g., "interior renovation").
2. **Dual-View Visual Learning**: We plan to explore whether combining aerial context (ROOFTOP-level satellite images capturing the building footprint) with ground-level context (Google Street View images capturing the facade) provides a statistically significant improvement over single-view models when predicting costs. 
3. **Handling High Target Variance via Stratification**: Given our target ranges from hundred-dollar permits to billion-dollar federal contracts, we will evaluate whether a unified hierarchical model outperforms specialized single-modality models stratified by project scale.

We will compare our multimodal models against a robust tabular+text baseline (XGBoost + TF-IDF) to quantify the exact value-add of visual and spatial features.

## 4. Execution Details

**Dataset(s)**
We will utilize the newly compiled **Massachusetts Construction Project Dataset**.
*   **Composition**: 38 validated projects spanning federal contracts (USAspending) and local permits (Boston.gov).
*   **Modalities**: 
    *   *Text*: Project descriptions and titles.
    *   *Tabular*: Target award amounts, contractor names, project types, FEMA flood zone data.
    *   *Geospatial/Visual*: Geocoded coordinates, leading to 600x600 OpenStreetMap satellite images for localized projects.
*   **Data Collection Plan**: We have currently collected the base multimodal dataset comprising text, tabular, and satellite imagery. Our immediate next step is to programmatically enable the Google Street View Static API to scrape 600x400 ground-level photos for the geocoded projects, effectively doubling our visual data and completing the dual-view setup.

**Evaluation Metrics**
*   **Quantitative**: Because the target variable (`target_amount`) spans several orders of magnitude, we will evaluate models on the log-transformed target (`log_target_amount`). Primary metrics will be Mean Absolute Error (MAE), Root Mean Squared Error (RMSE), and R-squared ($R^2$). 
*   **Qualitative**: We will perform a visual similarity analysis (using Cosine Similarity on visual embeddings) to qualitatively assess if the model groups similar construction sites logically. 

**Experimental Setup**
*   **Research Question**: Does multimodal fusion of textual descriptions and dual-view imagery improve construction cost prediction over text/tabular-only models?
*   **Experiments**: 
    1. *Baseline*: Train Linear Regression and XGBoost on text length, project type, and TF-IDF vectors of project descriptions.
    2. *Vision-Only*: Fine-tune ResNet50 on satellite images.
    3. *Multimodal Fusion*: Extract 512-dimensional embeddings from Vision and Text branches, concatenate with tabular features, and train a final Random Forest/Dense layer regressor.
*   **Risks & Mitigation**: 
    *   *Risk*: Small sample size (38 projects) leading to severe overfitting. 
    *   *Mitigation*: We will mitigate this using aggressive cross-validation (5-fold or leave-one-out), utilizing heavily frozen pre-trained weights (zero-shot/few-shot feature extraction) rather than training deep networks from scratch, and strategically relying on simpler regression heads. We will also expand our dataset geographically if needed.

## 5. Timeline and Team Responsibilities

We expect equal contribution from all N team members.

*   **Weeks 1-2 (Data Engineering)**: 
    *   *Team Member A*: Enable Street View API, collect street-level images, and align coordinate matrices. 
    *   *Team Member B*: Clean text descriptions, handle missing tabular imputations, and format PyTorch datasets.
*   **Weeks 3-4 (Baseline & Feature Extraction)**:
    *   *Team Member A*: Extract ResNet50/ViT visual embeddings from images. 
    *   *Team Member B*: Train text/tabular baselines (XGBoost) and evaluate performance.
*   **Weeks 5-6 (Multimodal Fusion Model)**:
    *   *Team Member A & B*: Jointly design the fusion architecture, combine embeddings, and train the multimodal regression model using Leave-One-Out Cross-Validation.
*   **Weeks 7-8 (Analysis & Report Writing)**:
    *   *Team Member A*: Generate visualizations, visual similarity matrices, and error analysis.
    *   *Team Member B*: Compile final metrics, draft the NeurIPS formatted final report, and finalize Github repository formatting. 
