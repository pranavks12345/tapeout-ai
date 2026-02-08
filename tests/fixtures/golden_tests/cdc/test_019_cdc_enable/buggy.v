module cdc_enable(
    input clk_src,
    input clk_dst,
    input enable_src,
    output reg enable_dst
);
    always @(posedge clk_dst) begin
        enable_dst <= enable_src;  // Enable crossing domains
    end
endmodule
